"""Local CPU adaptation of official SWEeper product and browser isolation."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile
import urllib.request
import uuid
import zipfile

try:
    import yaml
except ModuleNotFoundError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work/new-bench-runtime/controller'))
    import yaml

from .bulk_review import save
from .new_bench_remote import E2ERemote, ROOT, payload_identity
from .sweeper_verifier import verify, official_viewport


PORT_BRIDGE = '''import asyncio
async def client(reader, writer):
    try:
        upstream_reader, upstream_writer = await asyncio.open_connection('127.0.0.1', 3000)
        async def copy(source, target):
            try:
                while data := await source.read(65536):
                    target.write(data)
                    await target.drain()
            finally:
                target.close()
        await asyncio.gather(copy(reader, upstream_writer), copy(upstream_reader, writer))
    except (OSError, ConnectionError):
        writer.close()
async def main():
    server = await asyncio.start_server(client, '127.0.0.1', 13200)
    async with server:
        await server.serve_forever()
asyncio.run(main())
'''


def original_container_command(config):
    entrypoint, command = config.get('Entrypoint') or [], config.get('Cmd') or []
    if not isinstance(entrypoint, list) or not isinstance(command, list):
        raise ValueError('Official Docker runtime command must use argv arrays')
    return ['--entrypoint', entrypoint[0] if entrypoint else ''], entrypoint[1:] + command


class SweeperRemote(E2ERemote):
    def __init__(self, host, job, row, campaign):
        super().__init__(host, job, row, campaign)
        self.request.update(kind='sweeper', cpus=6, memory_gib=16)
        self.browser_image = 'ghcr.io/evigbyen/evaluation-codex:alpha'

    def sync(self, material=None):
        from .shared_storage import ensure_shared_storage
        ensure_shared_storage(self)
        self.material = material
        from .sweeper_workflow_corrections import canonical_workflow_source
        _,workflow_digest=canonical_workflow_source(self.row,self.request)
        self.request['canonical_workflow_source_sha256']=workflow_digest
        from .assertion_repairs import configure_assertion_repairs
        configure_assertion_repairs(self,material)
        archive = self.job / 'payload.tar.gz'
        with tarfile.open(archive, 'w:gz') as tf:
            for name, target in [('e2e_worker.py', 'worker.py'), ('capture_plugin.py', 'capture_plugin.py'),
                                 ('sweeper_probe_worker.py', 'probe_worker.py'), ('sweflip_browser.py', 'sweflip_browser.py')]:
                tf.add(ROOT / 'sweflip' / name, arcname=target)
            for wheel in sorted((ROOT / 'work/new-bench-runtime/wheels').glob('*.whl')):
                with zipfile.ZipFile(wheel) as z:
                    for name in z.namelist():
                        if name.endswith('/'):
                            continue
                        body = z.read(name)
                        info = tarfile.TarInfo('probe-libs/' + name)
                        info.size = len(body)
                        tf.addfile(info, io.BytesIO(body))
            values = {'request.json': json.dumps(self.request).encode(), 'pytest.ini': b'[pytest]\n'}
            if material is not None:
                values['material.json'] = json.dumps(material).encode()
            for name, body in values.items():
                info = tarfile.TarInfo(name)
                info.size = len(body)
                tf.addfile(info, io.BytesIO(body))
        self.identity = payload_identity(archive, [Path(__file__), ROOT / 'sweflip/new_bench_remote.py',
                                                  ROOT / 'sweflip/sweeper_revision_sources.py',
                                                  ROOT / 'sweflip/sweeper_workflow_corrections.py',
                                                  ROOT / 'sweflip/assertion_repairs.py',
                                                  ROOT / 'sweflip/round_revision_assertions.py',
                                                  ROOT / 'sweflip/sweeper_semantics.py',
                                                  ROOT / 'sweflip/model.py',
                                                  ROOT / 'sweflip/sweeper_verifier.py'], self.row)
        self.payload = self.remote + '/payload-' + self.identity[:16]
        self.shell(['mkdir', '-p', self.payload])
        subprocess.run(['scp', '-q', str(archive), self.host + ':' + self.payload + '/payload.tar.gz'], check=True, timeout=120)
        self.shell(['tar', '-xzf', self.payload + '/payload.tar.gz', '-C', self.payload])
        save(self.job / 'request.json', self.request)

    def prepare_reference(self):
        from .sweeper_sources import ensure_sources
        ensure_sources(self)
        record = self.job / 'environment.json'
        if record.exists():
            env = json.loads(record.read_text())
            if env['host'] != self.host:
                raise RuntimeError('Resume on original reference host: ' + env['host'])
            self.reference_image = env['reference_image_id']
            self.browser_image = env['browser_image_id']
            self.base_image = env['base_image_id']
            return
        self.pull(self.row['original_image'])
        self.pull(self.browser_image)
        from .registry_transport import inspect
        original = inspect(self, self.row['original_image'])
        browser = inspect(self, self.browser_image)
        source = self.row['source_row']
        repo = source['repo'].removeprefix('https://github.com/').removesuffix('.git')
        manifests = {}
        for state, ref in [('base', source['base_commit']), ('reference', source['reference_commit'])]:
            path = self.job / (state + '-source.tar.gz')
            if not path.exists():
                path.write_bytes(urllib.request.urlopen('https://codeload.github.com/' + repo + '/tar.gz/' + ref, timeout=180).read())
            manifests[state] = dict(commit=ref, archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            subprocess.run(['scp', '-q', str(path), self.host + ':' + self.remote + '/' + path.name], check=True, timeout=180)
        container = 'niufang-sweflip-reference-' + self.job.name + '-' + uuid.uuid4().hex[:8]
        try:
            self.shell(['docker', 'run', '--name', container, '--label', 'sweflip.owner=niufang', '--network', 'none',
                '--mount', 'type=bind,src=' + self.remote + ',dst=/construction,readonly',
                '--entrypoint', 'bash', original['Id'], '-c',
                'mkdir -p /workspace/product /sweflip-original-base && '
                'tar -xzf /construction/reference-source.tar.gz --strip-components=1 -C /workspace/product && '
                'tar -xzf /construction/base-source.tar.gz --strip-components=1 -C /sweflip-original-base && '
                'ln -s /workspace/product /app'], timeout=180)
            self.shell(['docker', 'commit', container, self.reference_image], timeout=180)
        finally:
            self.shell(['docker', 'rm', container])
        completed = json.loads(self.shell(['docker', 'image', 'inspect', self.reference_image]))[0]
        self.reference_image = completed['Id']
        self.browser_image = browser['Id']
        base_container = container + '-base'
        base_tag = 'niufang-sweflip-new-base:' + self.job.name
        try:
            self.shell(['docker', 'run', '--name', base_container, '--network', 'none',
                '--label', 'sweflip.owner=niufang',
                '--mount', 'type=bind,src=' + self.remote + ',dst=/construction,readonly',
                '--entrypoint', 'bash', original['Id'], '-c',
                'mkdir -p /workspace/product && tar -xzf /construction/base-source.tar.gz '
                '--strip-components=1 -C /workspace/product && ln -s /workspace/product /app'])
            self.shell(['docker', 'commit', base_container, base_tag], timeout=180)
        finally:
            self.shell(['docker', 'rm', base_container])
        self.base_image = json.loads(self.shell(['docker', 'image', 'inspect', base_tag]))[0]['Id']
        save(record, dict(host=self.host, original_image_id=original['Id'],
            original_pinned_image=original.get('RepoDigests', []), reference_image_id=completed['Id'],
            browser_image_id=browser['Id'], browser_pinned_image=browser.get('RepoDigests', []),
            base_image_id=self.base_image,
            sources=manifests, adapter='CPU Docker product + browser; official workflow prompt, local Responses transport',
            official_modal_or_codex_cli_used=False, solver_rollout_verified=False))

    def construction_source(self, destination, out, state, action):
        """Use the evaluator's Python, never require tools in product images.

        This source mount exists only during trusted construction. Browser
        evaluation and generated probes receive no product source mount.
        """
        source = destination + '/construction-source'
        from .sweeper_revision_sources import construction_binding
        binding = construction_binding(self, state)
        archive = (binding['remote_archive'] if binding else self.remote + '/' +
                   ('base-source.tar.gz' if state == 'base' else 'reference-source.tar.gz'))
        if binding and self.shell(['sha256sum', archive]).split()[0] != binding['archive_sha256']:
            raise ValueError('Paired SWEeper construction archive changed on host')
        self.shell(['mkdir', '-p', source])
        if action=='apply':
            # apply_reference only reads exact edited/deleted files and creates
            # explicit new files. Avoid rewriting the entire dependency tree to
            # shared storage for every native group; tests still use the full
            # actual image and receive no construction-source mount.
            import inspect
            from .sweeper_revision_sources import extract_patch_inputs
            script=('import json,os,sys,tarfile\nfrom pathlib import Path,PurePosixPath\n'
                +inspect.getsource(extract_patch_inputs)
                +'\nextract_patch_inputs(sys.argv[1],sys.argv[2],json.loads(sys.argv[3]))\n')
            material=getattr(self,'material',None) or {}
            selected=dict(reference_edits=[dict(path=row['path']) for row in material.get('reference_edits',[])],
                reference_create_files={name:None for name in material.get('reference_create_files',{})},
                reference_delete_files=material.get('reference_delete_files',[]))
            self.shell(['python3','-c',script,archive,source,json.dumps(selected)],timeout=600)
        else:
            self.shell(['tar','-xzf',archive,'--strip-components=1','-C',source],timeout=600)
        command = 'mkdir -p /tests && python3 /payload/worker.py ' + action
        self.shell(['docker', 'run', '--rm', '--network', 'none', '--cpus', '2', '--memory', '4g',
            '--label', 'sweflip.owner=niufang',
            '--mount', 'type=bind,src=' + source + ',dst=/app',
            '--mount', 'type=bind,src=' + self.payload + ',dst=/payload,readonly',
            '--mount', 'type=bind,src=' + destination + ',dst=/results',
            '--entrypoint', 'bash', self.browser_image, '-c', command], timeout=180)
        return source

    def collect_probe_evidence(self, destination, out):
        """Return the probe outputs without copying construction source."""
        archive = destination + '/probe-evidence.tar.gz'
        pack = ('import pathlib,sys,tarfile;root=pathlib.Path(sys.argv[1]);'
                'names=["result.json","capture.json","stdout.txt","stderr.txt"];'
                'tf=tarfile.open(root/"probe-evidence.tar.gz","w:gz");'
                '[tf.add(root/n,arcname=n) for n in names if (root/n).is_file()];tf.close()')
        self.shell(['python3', '-c', pack, destination])
        local_archive = out / 'probe-evidence.tar.gz'
        subprocess.run(['scp', '-q', self.host + ':' + archive, str(local_archive)], check=True, timeout=120)
        with tarfile.open(local_archive) as tf:
            if any(m.name not in {'result.json', 'capture.json', 'stdout.txt', 'stderr.txt'}
                   or not m.isfile() for m in tf.getmembers()):
                raise RuntimeError('Unexpected browser probe evidence archive contents')
            tf.extractall(out, filter='data')

    def product_runtime(self):
        if hasattr(self, 'original_runtime_config'):
            return original_container_command(self.original_runtime_config)
        environment = json.loads((self.job / 'environment.json').read_text(encoding='utf-8'))
        original = json.loads(self.shell(['docker', 'image', 'inspect', environment['original_image_id']]))[0]
        config = original['Config']
        save(self.job / 'runtime-config.json', dict(original_image_id=original['Id'],
            entrypoint=config.get('Entrypoint'), command=config.get('Cmd'),
            official_product_port=3000, browser_url_port=13200,
            network='none; browser and TCP forwarding share the product namespace',
            startup='Original image command; product-yarn start with HOST=0.0.0.0 PORT=3000 BROWSER=none'))
        return original_container_command(config)

    def execute(self, action, state='round1', group='upstream', label=None):
        label = label or action + '-' + state + '-' + group
        out = self.job / 'execution' / label
        expected = 'context.json' if action == 'prepare' else 'result.json'
        image = self.base_image if state == 'base' else self.reference_image
        source_identity = None
        if action == 'prepare' or state == 'round2':
            from .sweeper_revision_sources import construction_binding
            binding = construction_binding(self, state)
            source_identity = binding['archive_sha256'] if binding else None
        identity = hashlib.sha256(json.dumps([self.identity, image, self.browser_image, action,
            state, group, source_identity]).encode()).hexdigest()
        if (out / expected).exists() and (out / 'identity.json').exists():
            record = json.loads((out / expected).read_text())
            if json.loads((out / 'identity.json').read_text()) == identity and record.get('ok', action == 'prepare') and not record.get('native_infrastructure_errors'):
                return record
        suffix = label + '-' + uuid.uuid4().hex[:10]
        destination = self.remote + '/execution/' + suffix
        self.shell(['mkdir', '-p', destination])
        if out.exists():
            import shutil
            history = self.job / 'execution-history' / suffix
            history.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(out), str(history))
        out.mkdir(parents=True)
        product = 'niufang-sweflip-product-' + self.job.name + '-' + uuid.uuid4().hex[:8]
        browsers = []
        try:
            entrypoint, command = self.product_runtime()
            trial_env=(['-e','GIT_CONFIG_COUNT=1','-e','GIT_CONFIG_KEY_0=safe.directory',
                        '-e','GIT_CONFIG_VALUE_0=/workspace/product']
                       if self.request.get('trial_solver_snapshot') else [])
            self.shell(['docker', 'run', '-d', '--name', product, '--label', 'sweflip.owner=niufang',
                '--network', 'none', '--cpus', '6', '--memory', '16g',
                *trial_env, *entrypoint, image, *command])
            if action == 'prepare':
                self.construction_source(destination, out, state, 'prepare')
                subprocess.run(['scp', '-q', self.host + ':' + destination + '/context.json', str(out / expected)], check=True, timeout=120)
                raw = json.loads((out / expected).read_text())
                # Attach base evidence only for selected public source paths;
                # never assume a reference-only attribute existed beforehand.
                paths = raw.get('source_paths', [])
                with tarfile.open(self.job / 'base-source.tar.gz') as tf:
                    entries = {m.name.split('/', 1)[1]: m for m in tf.getmembers() if m.isfile() and '/' in m.name}
                    raw['base_source_files'] = {n: tf.extractfile(entries[n]).read().decode('utf-8') if n in entries else None for n in paths}
                save(out / expected, raw)
                save(out / 'identity.json', identity)
                return raw
            paths = set(self.request.get('source_paths', []))
            material = self.material or {}
            paths |= {e['path'] for e in material.get('reference_edits', [])}
            paths |= set(material.get('reference_create_files', {})) | set(material.get('reference_delete_files', []))
            if state == 'round2':
                source = self.construction_source(destination, out, state, 'apply')
                changed = {e['path'] for e in material.get('reference_edits', [])} | set(material.get('reference_create_files', {}))
                for name in sorted(changed):
                    self.shell(['docker', 'exec', product, 'mkdir', '-p', '/workspace/product/' + str(Path(name).parent).replace('\\', '/')])
                    self.shell(['docker', 'cp', source + '/' + name, product + ':/workspace/product/' + name])
                for name in material.get('reference_delete_files', []):
                    # worker.safe() already validated these exact material paths.
                    self.shell(['docker', 'exec', product, 'rm', '--', '/workspace/product/' + name])
            source_hashes = {}
            # Read the actual running product bytes via docker cp, without
            # installing Python or changing its production dependencies.
            for name in sorted(paths):
                target = out / 'source-hashes' / name
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = destination + '/hash-source'
                try:
                    existence = self.shell(['docker', 'exec', product, 'bash', '-c',
                        'if test -f "$1"; then echo present; else echo missing; fi',
                        'sweflip-file', '/workspace/product/' + name]).strip()
                    if existence == 'missing':
                        source_hashes[name] = None
                        continue
                    self.shell(['docker', 'cp', product + ':/workspace/product/' + name, temporary])
                    subprocess.run(['scp', '-q', self.host + ':' + temporary, str(target)], check=True, timeout=120)
                    source_hashes[name] = hashlib.sha256(target.read_bytes()).hexdigest()
                except RuntimeError:
                    raise
            self.shell(['docker', 'exec', '-d', '-e', 'PORT=3000', '-e', 'HOST=0.0.0.0', '-e', 'BROWSER=none', product,
                        'bash', '-lc', 'cd /workspace/product && product-yarn start >/tmp/sweflip-product.log 2>&1'])
            bridge = product + '-port-bridge'
            browsers.append(bridge)
            self.shell(['docker', 'run', '-d', '--name', bridge, '--label', 'sweflip.owner=niufang',
                '--network', 'container:' + product, '--cpus', '1', '--memory', '128m',
                '--entrypoint', 'python3', self.browser_image, '-c', PORT_BRIDGE])
            ready = ['docker', 'exec', product, 'bash', '-c',
                'for i in $(seq 1 120); do code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 http://127.0.0.1:3000/ || true); '
                'if [ "$code" != 000 ] && [ "$code" -lt 500 ]; then exit 0; fi; sleep 3; done; tail -100 /tmp/sweflip-product.log; exit 1']
            self.shell(ready, timeout=650)
            manifest = hashlib.sha256(self.row['source_row']['workflows'].encode()).hexdigest()
            from .sweeper_workflow_corrections import effective_workflow_source
            workflow_text,workflow_receipt=effective_workflow_source(self.row,self.material,self.request,state)
            if group == 'upstream':
                statuses, verdicts = {}, {}
                workflows = ([self.request['exploration_workflow']] if action == 'explore' else
                             yaml.safe_load(workflow_text)['workflows'])
                for workflow in workflows:
                    viewport = official_viewport(workflow)
                    browser = product + '-browser-' + str(len(browsers))
                    browsers.append(browser)
                    self.shell(['docker', 'run', '-d', '--name', browser, '--label', 'sweflip.owner=niufang',
                        '--network', 'container:' + product, '--cpus', '2', '--memory', '4g',
                        '--entrypoint', '/usr/bin/chromium', self.browser_image,
                        '--headless', '--no-sandbox', '--disable-dev-shm-usage',
                        '--window-size=' + str(viewport['width']) + ',' + str(viewport['height']),
                        '--remote-debugging-port=9222', 'about:blank'])
                    self.shell(['docker', 'exec', browser, 'bash', '-c',
                        'for i in $(seq 1 20); do curl -sf http://127.0.0.1:9222/json/version >/dev/null && exit 0; sleep 1; done; exit 1'])
                    set_viewport = ('from playwright.sync_api import sync_playwright;'
                        'p=sync_playwright().start();b=p.chromium.connect_over_cdp("http://127.0.0.1:9222");'
                        'b.contexts[0].pages[0].set_viewport_size(' + repr(viewport) + ');p.stop()')
                    self.shell(['docker', 'exec', browser, 'python3', '-c', set_viewport])
                    verdict = verify(self, browser, workflow, out / workflow['id'], max_turns=20 if action == 'explore' else 60)
                    verdicts[workflow['id']] = verdict
                    statuses[workflow['id']] = {'pass': 'PASSED', 'fail': 'FAILED', 'uncertain': 'ERROR'}[verdict['result']]
                    self.shell(['docker', 'rm', '-f', browser])
                    browsers.remove(browser)
                record = dict(ok=True, statuses=statuses, verdicts=verdicts, test_sha256={},
                    native_infrastructure_errors=['Browser workflow uncertain'] if 'ERROR' in statuses.values() else [])
                if action == 'explore':
                    observations = []
                    for path in sorted((out / workflows[0]['id']).glob('tool-*.json')):
                        observations.append(json.loads(path.read_text(encoding='utf-8')))
                    record['ui_observation_transcript'] = observations
                save(out / 'failed-test-context.json', {w['id']: w for w in workflows})
            else:
                browser = product + '-probes'
                browsers.append(browser)
                self.shell(['docker', 'run', '--name', browser, '--label', 'sweflip.owner=niufang',
                    '--network', 'container:' + product, '--cpus', '4', '--memory', '8g',
                    '--mount', 'type=bind,src=' + self.payload + ',dst=/payload,readonly',
                    '--mount', 'type=bind,src=' + destination + ',dst=/results',
                    '--entrypoint', 'python3', self.browser_image, '/payload/probe_worker.py', group], timeout=1000)
                self.collect_probe_evidence(destination, out)
                record = json.loads((out / expected).read_text())
                if record.get('semantic_assertions'):
                    from .sweeper_semantics import adjudicate
                    record = adjudicate(record, out)
            record.update(state=state, group=group, source_sha256=source_hashes,
                          original_test_manifest_sha256=manifest)
            if workflow_receipt:
                # Bind the actual selected evaluation copy after native work;
                # only upstream runs claim execution of those workflow steps.
                _,after_receipt=effective_workflow_source(self.row,self.material,self.request,state)
                if after_receipt!=workflow_receipt:raise ValueError('Workflow source changed during native execution')
                record['assertion_repair_policy_sha256']=workflow_receipt['policy_sha256']
                record['executed_assertion_attestation']=dict(workflow_receipt,verified_after_native_execution=True,
                    official_workflows_executed=group=='upstream' and action!='explore',
                    executed_workflow_ids=[w['id'] for w in workflows] if group=='upstream' else [],
                    workflow_source_bound_for_phase=True)
                save(out/'assertion-repairs.json',workflow_receipt)
            save(out / expected, record)
            save(out / 'identity.json', identity)
            return record
        finally:
            for container in browsers + [product]:
                try:
                    self.shell(['docker', 'rm', '-f', container])
                except Exception:
                    pass
