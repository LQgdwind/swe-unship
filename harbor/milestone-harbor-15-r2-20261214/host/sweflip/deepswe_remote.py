"""Frozen DeepSWE images and native verifier transported to existing CPU hosts."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import uuid
import zipfile
import shlex

from .bulk_review import save
from .new_bench_remote import E2ERemote, ROOT, payload_identity


def reference_command(base_commit):
    resolved = '$(git rev-parse --verify ' + shlex.quote(base_commit + '^{commit}') + ')'
    return ('git config --global --add safe.directory /app && '
        'test "$(git rev-parse HEAD)" = "' + resolved + '" && '
        'git apply --check /solution/solution.patch && bash -e /solution/solve.sh && '
        'git apply --reverse --check /solution/solution.patch')


def thin_archive(remote,image,cache):
    """Omit only an exact ordered prefix already present in Docker's content store."""
    receipt=json.loads((cache/'receipt.json').read_text())
    config=json.loads((ROOT/'work/deepswe-registry-blobs'/receipt['image_id'].split(':')[1]).read_text())
    desired=config['rootfs']['diff_ids']
    ids=remote.shell(['docker','image','ls','--format','{{.ID}}','public.ecr.aws/d3j8x8q7/swe-bench-202605']).split()
    prefixes=[]
    if ids:
        for line in remote.shell(['docker','image','inspect','--format','{{json .RootFS.Layers}}',*ids]).splitlines():
            layers=json.loads(line);count=0
            for actual,expected in zip(layers,desired):
                if actual!=expected:break
                count+=1
            prefixes.append(count)
    prefix=max(prefixes,default=0)
    if not prefix:return cache/'docker-image.tar.gz',dict(cached_prefix_layers=0)
    skipped={digest.split(':')[1]+'/layer.tar' for digest in desired[:prefix]}
    archive=cache/('docker-image-thin-'+hashlib.sha256(json.dumps(desired[:prefix]).encode()).hexdigest()[:16]+'.tar.gz')
    if not archive.exists():
        with tarfile.open(cache/'docker-image.tar.gz') as source,tarfile.open(archive,'w:gz',compresslevel=1) as output:
            for member in source:
                if member.name not in skipped:
                    output.addfile(member,source.extractfile(member) if member.isfile() else None)
    return archive,dict(cached_prefix_layers=prefix,cached_prefix_diff_ids=desired[:prefix],
        official_image_id=receipt['image_id'],archive_bytes=archive.stat().st_size)


class DeepSWERemote(E2ERemote):
    def __init__(self,host,job,row,campaign):
        super().__init__(host,job,row,campaign)
        self.request.update(kind='deepswe',base_commit=row['base_commit'],test_timeout=row['test_timeout'])
        self.reference_image='niufang-sweflip-deepswe-reference:'+row['instance_id']

    def canonical_upstream_assertions(self,upstream):
        """Read native test bytes after prepare on the independent original image."""
        import inspect
        from .e2e_worker import native_assertion_manifest,assertion_policy_hash
        collector=inspect.getsource(native_assertion_manifest)
        original=(json.loads((self.job/'environment.json').read_text())['original_image_id']
            if (self.job/'environment.json').exists() else self.original_image()['Id'])
        binding=dict(original_image_id=original,base_commit=self.row['base_commit'],
            official_test_sha256=self.request['original_test_sha256'],
            collector_sha256=hashlib.sha256(collector.encode()).hexdigest(),policy='prepared-native-assertion-files-v1')
        cache=self.job/'canonical-upstream-assertion-manifest.json'
        if cache.exists():
            previous=json.loads(cache.read_text(encoding='utf8'))
            if previous.get('binding')==binding:return previous
        bootstrap=self.job/'canonical-upstream-bootstrap.tar.gz'
        request=dict(original_test_sha256=self.request['original_test_sha256'],base_commit=self.row['base_commit'],context_source_paths=[])
        with tarfile.open(bootstrap,'w:gz') as tf:
            tf.add(ROOT/'sweflip/deepswe_worker.py',arcname='worker.py')
            tf.add(ROOT/'sweflip/e2e_worker.py',arcname='e2e_worker.py')
            for path in sorted((upstream/'tests').rglob('*')):
                if path.is_file():tf.add(path,arcname=path.relative_to(upstream).as_posix())
            body=json.dumps(request).encode();info=tarfile.TarInfo('request.json');info.size=len(body);tf.addfile(info,io.BytesIO(body))
        directory=self.remote+'/canonical-upstream-'+assertion_policy_hash(binding)[:16]
        self.shell(['mkdir','-p',directory])
        subprocess.run(['scp','-q',str(bootstrap),self.host+':'+directory+'/bootstrap.tar.gz'],check=True,timeout=7200)
        self.shell(['tar','-xzf',directory+'/bootstrap.tar.gz','-C',directory])
        program='import sys,json;sys.path.insert(0,"/payload");from e2e_worker import native_assertion_manifest;print(json.dumps(native_assertion_manifest("/app")))'
        command='mkdir -p /tests /results /logs/verifier && cp -a /payload/tests/. /tests/ && python3 /payload/worker.py prepare && '+shlex.join(['python3','-c',program])
        actual=json.loads(self.shell(['docker','run','--rm','--network','none','--cpus','2','--memory','3g',
            '--label','sweflip.owner=niufang','--mount','type=bind,src='+directory+',dst=/payload,readonly',
            '--entrypoint','bash',original,'-ec',command],timeout=360))
        if not actual.get('files') or actual.get('omitted'):
            save(self.job/'canonical-upstream-assertion-collection-failure.json',dict(binding=binding,collection=actual))
            raise ValueError('Independent original native assertion collection incomplete: '+json.dumps(actual.get('omitted',[])))
        receipt=dict(actual,binding=binding,independently_prepared_original_image=True,
            original_test_patch_unchanged=True,source_collection_only=True,production_source_not_restored=True)
        save(cache,receipt)
        return receipt

    def canonical_test_files(self,names):
        """Collect requested full canonical bodies from a prepared original clone."""
        from .e2e_worker import assertion_policy_hash
        from pathlib import PurePosixPath
        names=sorted(set(names))
        manifest=self.request.get('canonical_upstream_assertion_manifest',{})
        expected=manifest.get('files',{})
        if not names or any(n not in expected or PurePosixPath(n).is_absolute()
            or '..' in PurePosixPath(n).parts or ':' in n or '\\' in n for n in names):
            raise ValueError('Canonical body collection requires frozen repository-relative identities')
        binding=manifest['binding']
        identity=assertion_policy_hash(dict(binding=binding,names=names))[:20]
        cache=self.job/('canonical-test-bodies-'+identity+'.json')
        def checked(value):
            if value.get('binding')!=binding or set(value.get('files',{}))!=set(names):
                raise ValueError('Canonical body receipt has different identities')
            for name,body in value['files'].items():
                if hashlib.sha256(body.encode('utf8')).hexdigest()!=expected[name]:
                    raise ValueError('Collected canonical body differs from frozen native manifest: '+name)
            return value['files']
        if cache.exists():return checked(json.loads(cache.read_text(encoding='utf8')))
        upstream=ROOT/self.row['source_directory']
        for name,digest in self.row['frozen_files'].items():
            if hashlib.sha256((upstream/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('Frozen benchmark source changed: '+name)
        bootstrap=self.job/('canonical-body-bootstrap-'+identity+'.tar.gz')
        request=dict(original_test_sha256=binding['official_test_sha256'],
            base_commit=self.row['base_commit'],context_source_paths=[])
        with tarfile.open(bootstrap,'w:gz') as tf:
            for module in ['deepswe_worker.py','e2e_worker.py']:
                tf.add(ROOT/'sweflip'/module,arcname='worker.py' if module=='deepswe_worker.py' else module)
            for path in sorted((upstream/'tests').rglob('*')):
                if path.is_file():tf.add(path,arcname=path.relative_to(upstream).as_posix())
            body=json.dumps(request).encode();entry=tarfile.TarInfo('request.json');entry.size=len(body);tf.addfile(entry,io.BytesIO(body))
        directory=self.remote+'/canonical-bodies-'+identity
        self.shell(['mkdir','-p',directory])
        subprocess.run(['scp','-q',str(bootstrap),self.host+':'+directory+'/bootstrap.tar.gz'],check=True,timeout=7200)
        self.shell(['tar','-xzf',directory+'/bootstrap.tar.gz','-C',directory])
        program=('import json,pathlib; names=json.loads('+repr(json.dumps(names))+'); '
            'print(json.dumps({n:(pathlib.Path("/app")/n).read_bytes().decode("utf8") for n in names}))')
        command='mkdir -p /tests /results /logs/verifier && cp -a /payload/tests/. /tests/ && python3 /payload/worker.py prepare && '+shlex.join(['python3','-c',program])
        files=json.loads(self.shell(['docker','run','--rm','--network','none','--cpus','2','--memory','3g',
            '--label','sweflip.owner=niufang','--mount','type=bind,src='+directory+',dst=/payload,readonly',
            '--entrypoint','bash',binding['original_image_id'],'-ec',command],timeout=360))
        result=dict(binding=binding,files=files,independently_prepared_original_image=True,
            original_test_patch_unchanged=True,source_collection_only=True)
        bodies=checked(result);save(cache,result);return bodies

    def sync(self,material=None):
        from .shared_storage import ensure_shared_storage
        ensure_shared_storage(self)
        self.bind_controller_runtime()
        correction=self.job/'reference-completion-correction.json'
        if correction.exists():
            proposal=json.loads(correction.read_text(encoding='utf-8'))
            self.request['source_paths']=sorted(set(self.request.get('source_paths',[])) |
                {patch['path'] for patch in proposal.get('patches',[])})
        self.material=material
        typecheck=(material or {}).get('original_typecheck_gate')
        if typecheck:
            if self.row['id']!='deepswe-dynamodb-toolbox-lazy-recursive-schemas' or typecheck!={'policy':'dynamodb_existing_strict_tsc_v1'}:
                raise ValueError('Unsupported original typecheck activation')
            self.request['original_typecheck_gate_policy']=typecheck['policy']
        else:self.request.pop('original_typecheck_gate_policy',None)
        from .module_semantics_review import POLICY as MODULE_POLICY,requires_module_semantics
        if self.row['id']=='deepswe-abs-module-cache-flags' and requires_module_semantics(material or {}):
            self.request['module_semantics_review_policy']=MODULE_POLICY
        from .pest_semantics_review import POLICY as PEST_POLICY,requires_pest_semantics
        if self.row['id']=='deepswe-pest-character-class-coalescing' and requires_pest_semantics(material or {}):
            self.request['pest_semantics_review_policy']=PEST_POLICY
        from .actionlint_diagnostic_semantics_review import POLICY as ACTIONLINT_POLICY,requires_actionlint_diagnostic_semantics
        if self.row['id']=='deepswe-actionlint-action-pinning-lint':
            if requires_actionlint_diagnostic_semantics(material or {}):
                self.request['actionlint_diagnostic_semantics_review_policy']=ACTIONLINT_POLICY
            elif self.request.get('actionlint_diagnostic_semantics_review_policy'):
                raise ValueError('Required Actionlint dynamic diagnostic semantics policy removed')
            if (self.job/'contract-audit-source.json').exists():
                marker=json.loads((self.job/'contract-audit-source.json').read_text(encoding='utf-8'))
                if (Path(marker['audit_folder'])/'actionlint-diagnostic-semantic-policy-implementation-v1.json').exists() and not requires_actionlint_diagnostic_semantics(material or {}):
                    raise ValueError('Required audited Actionlint diagnostic policy removed')
        from .mobly_barrier_semantics_review import POLICY as MOBLY_POLICY,requires_mobly_barrier_semantics
        if self.row['id']=='deepswe-mobly-grouped-test-barriers' and requires_mobly_barrier_semantics(material or {}):
            self.request['mobly_barrier_semantics_review_policy']=MOBLY_POLICY
        elif self.request.get('mobly_barrier_semantics_review_policy'):
            raise ValueError('Required Mobly barrier identity policy was removed')
        if self.row['id']=='deepswe-narwhals-rolling-window-suite' and (self.job/'contract-audit-source.json').exists():
            from .source_cleanup_review import POLICY,requires_cleanup_review
            if requires_cleanup_review(material or {}):self.request['source_cleanup_review_policy']=POLICY
        if not self.request.get('cpu_affinity'):
            available=json.loads(self.shell(['python3','-c',
                'import json,os; print(json.dumps(sorted(os.sched_getaffinity(0))))']))
            count=int(self.request['cpus'])
            if len(available)<count:
                raise RuntimeError('Insufficient available CPU affinity for DeepSWE')
            self.request['cpu_affinity']=','.join(map(str,available[:count]))
        upstream=ROOT/self.row['source_directory']
        for name,digest in self.row['frozen_files'].items():
            assert hashlib.sha256((upstream/name).read_bytes()).hexdigest()==digest,'Frozen source changed: '+name
        self.request['original_test_sha256']={p.relative_to(upstream/'tests').as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (upstream/'tests').rglob('*') if p.is_file()}
        self.request['canonical_upstream_assertion_manifest']=self.canonical_upstream_assertions(upstream)
        # Approval must use the current independently collected inventory, even
        # when the collector was extended since this candidate's last checkpoint.
        if (material or {}).get('assertion_repairs') or self.request.get('assertion_repair_approval'):
            from .assertion_repairs import configure_assertion_repairs
            configure_assertion_repairs(self,material)
        archive=self.job/'payload.tar.gz'
        with tarfile.open(archive,'w:gz') as tf:
            for source,name in [('deepswe_worker.py','worker.py'),('deepswe_test_overlay.py','deepswe_test_overlay.py'),('e2e_worker.py','e2e_worker.py'),('capture_plugin.py','capture_plugin.py')]:
                tf.add(ROOT/'sweflip'/source,arcname=name)
            tf.add(ROOT/'sweflip/source_cleanup_review.py',arcname='source_cleanup_review.py')
            tf.add(ROOT/'sweflip/module_semantics_review.py',arcname='module_semantics_review.py')
            tf.add(ROOT/'sweflip/pest_semantics_review.py',arcname='pest_semantics_review.py')
            tf.add(ROOT/'sweflip/mobly_barrier_semantics_review.py',arcname='mobly_barrier_semantics_review.py')
            for wheel in sorted((ROOT/'work/new-bench-runtime/wheels').glob('*.whl')):
                with zipfile.ZipFile(wheel) as z:
                    for name in z.namelist():
                        if name.endswith('/'):continue
                        body=z.read(name); info=tarfile.TarInfo('probe-libs/'+name);info.size=len(body);tf.addfile(info,io.BytesIO(body))
            for directory in ['tests','solution']:
                for p in sorted((upstream/directory).rglob('*')):
                    if p.is_file():tf.add(p,arcname=p.relative_to(upstream).as_posix() if directory=='tests' else p.relative_to(upstream/'solution').as_posix())
            for name,body in (material or {}).get('test_files',{}).items():
                parts=name.replace('\\','/').split('/')
                if not name or name.startswith('/') or any(p in {'','.','..'} for p in parts):
                    raise ValueError('Invalid generated payload path: '+name)
                body=body.encode('utf-8');info=tarfile.TarInfo('generated-probes/'+'/'.join(parts))
                info.size=len(body);tf.addfile(info,io.BytesIO(body))
            for name,body in dict({'request.json':json.dumps(self.request).encode(),'pytest.ini':b'[pytest]\n'},
                    **({'material.json':json.dumps(material).encode()} if material is not None else {})).items():
                info=tarfile.TarInfo(name);info.size=len(body);tf.addfile(info,io.BytesIO(body))
        self.identity=payload_identity(archive,[Path(__file__),ROOT/'sweflip/new_bench_remote.py'],self.row)
        self.payload=self.remote+'/payload-'+self.identity[:16]
        self.shell(['mkdir','-p',self.payload])
        # Payloads contain the frozen upstream tests and solution checkout. Keep
        # the same generous transport bound as image uploads so a slow host
        # does not turn a resumable image recovery into a fresh infrastructure
        # failure.
        subprocess.run(['scp','-q',str(archive),self.host+':'+self.payload+'/payload.tar.gz'],check=True,timeout=7200)
        self.shell(['tar','-xzf',self.payload+'/payload.tar.gz','-C',self.payload])
        save(self.job/'request.json',self.request)

    def original_image(self):
        image=self.row['original_image']
        try:
            actual=json.loads(self.shell(['docker','image','inspect',image]))[0]
            if actual.get('RepoDigests'):
                return actual
            receipt=ROOT/'work/deepswe-registry-cache'/hashlib.sha256(image.encode()).hexdigest()[:20]/'receipt.json'
            if receipt.exists():
                verified=json.loads(receipt.read_text())
                if verified['image']==image and verified['image_id']==actual['Id'] and verified['all_compressed_and_uncompressed_layers_verified']:
                    actual['RepoDigests']=[verified['pinned_image']]
                    save(self.job/'image-transfer.json',dict(verified,host=self.host,host_configuration_digest_verified=True,
                        cache_reuse='Existing host image configuration matches independently verified official registry layers/config'))
                    return actual
        except RuntimeError:
            pass
        try:
            output=self.shell(['docker','pull',image],timeout=180)
            (self.job/'image-pull.log').write_text(output,encoding='utf-8')
            return json.loads(self.shell(['docker','image','inspect',image]))[0]
        except Exception as error:
            (self.job/'image-pull.log').write_text(str(error),encoding='utf-8')
        return self.download_verified_original(image)

    def download_verified_original(self,image):
        from .api_capacity import api_slot
        from .registry_fetch import fetch
        cache=ROOT/'work/deepswe-registry-cache'/hashlib.sha256(image.encode()).hexdigest()[:20]
        cache.mkdir(parents=True,exist_ok=True)
        archive=cache/'docker-image.tar.gz'
        with api_slot(cache/'leases',slots=1):
            receipt=cache/'receipt.json'
            if not receipt.exists() or not archive.exists():
                with api_slot(ROOT/'work/deepswe-registry-downloads',slots=2):
                    record=fetch(image,cache,os.environ.get('SWEFLIP_BOOTSTRAP_PROXY',''),load=False,
                        blob_cache=ROOT/'work/deepswe-registry-blobs',allow_deepswe_ecr=True)
            else:record=json.loads(receipt.read_text())
            assert record['image']==image and record['all_compressed_and_uncompressed_layers_verified']
            try:
                cached=json.loads(self.shell(['docker','image','inspect',image]))[0]
            except RuntimeError:
                cached={}
            if cached.get('Id')==record['image_id']:
                cached['RepoDigests']=[record['pinned_image']]
                save(self.job/'image-transfer.json',dict(record,host=self.host,
                    host_configuration_digest_verified=True,
                    cache_reuse='Verified image imported while waiting for archive lease'))
                return cached
            archive,prefix=thin_archive(self,image,cache)
            target=self.remote+'/official-image.tar.gz'
            self.shell(['mkdir','-p',self.remote])
            from .image_upload import upload_archive
            transfer=upload_archive(self,archive,target)
            digest=transfer['archive_sha256']
            self.shell(['docker','load','-i',target],timeout=1800)
            actual=json.loads(self.shell(['docker','image','inspect',image]))[0]
            assert actual['Id']==record['image_id'],'Image configuration mismatch after import'
            save(self.job/'image-transfer.json',dict(record,host=self.host,archive_sha256=digest,
                transferred_archive_verified=True,host_configuration_digest_verified=True,**prefix))
            actual['RepoDigests']=[record['pinned_image']]
            return actual

    def relay_original_image(self,image):
        """Optional same-cluster transport when a verified relay image is already cached."""
        relay='einsia-gpu192-26'
        def shell(args,timeout=120):
            p=subprocess.run(['ssh','-n','-T','-o','BatchMode=yes','-o','ConnectTimeout=15',relay,shlex.join(args)],
                capture_output=True,text=True,errors='replace',timeout=timeout)
            if p.returncode:raise RuntimeError(p.stderr[-3000:]+p.stdout[-3000:])
            return p.stdout
        shell(['docker','pull',image],timeout=1200)
        original=json.loads(shell(['docker','image','inspect',image]))[0]
        assert original['RepoDigests'],'Relay image lacks registry digest'
        from .shared_storage import CACHE_ROOT
        folder=CACHE_ROOT+'/deepswe-official-images/'+hashlib.sha256(image.encode()).hexdigest()[:20]
        target=folder+'/image.tar.gz'
        shell(['mkdir','-p',folder])
        # A file lock serializes exports of the same immutable image. No shared Docker pruning/configuration.
        recipe='set -euo pipefail; if ! test -s '+shlex.quote(target)+'; then docker save '+shlex.quote(original['Id'])+' | gzip -1 > '+shlex.quote(target+'.partial')+'; mv -- '+shlex.quote(target+'.partial')+' '+shlex.quote(target)+'; fi; sha256sum '+shlex.quote(target)
        digest=shell(['flock',folder+'/export.lock','bash','-c',recipe],timeout=1800).split()[0]
        assert self.shell(['sha256sum',target],timeout=180).split()[0]==digest,'Shared image archive mismatch'
        self.shell(['docker','load','-i',target],timeout=1800)
        actual=json.loads(self.shell(['docker','image','inspect',original['Id']]))[0]
        assert actual['Id']==original['Id'],'Transferred image configuration mismatch'
        self.shell(['docker','tag',actual['Id'],image])
        save(self.job/'image-transfer.json',dict(image=image,relay_host=relay,target_host=self.host,
            image_id=actual['Id'],registry_digests=original['RepoDigests'],archive=target,archive_sha256=digest,
            archive_verified_on_both_hosts=True,configuration_digest_verified=True))
        actual['RepoDigests']=original['RepoDigests']
        return actual

    def prepare_reference(self):
        record=self.job/'environment.json'
        if record.exists():
            env=json.loads(record.read_text())
            assert env['host']==self.host,'Resume on original host'
            try:
                self.shell(['docker','image','inspect','--format','{{.Id}}',env['reference_image_id']],timeout=30)
            except RuntimeError as error:
                if 'No such image' not in str(error):raise
                # Image cleanup can remove a completed reference while leaving
                # its receipt. Rebuild from the unchanged official image/patch;
                # retain the prior receipt instead of retrying a nonexistent ID.
                record.rename(record.with_name('environment-missing-image-'+uuid.uuid4().hex+'.json'))
                self.reference_image='niufang-sweflip-deepswe-reference:'+self.row['instance_id']
            else:
                self.reference_image=env['reference_image_id']
                from .reference_completion_correction import maybe_correct_reference
                maybe_correct_reference(self)
                return
        # ECR is directly reachable from this CPU network. Do not route through the GHCR-only fallback.
        original=self.original_image()
        assert original['RepoDigests'],'Official image lacks immutable registry provenance'
        container='niufang-sweflip-deepswe-reference-'+uuid.uuid4().hex[:12]
        command=reference_command(self.row['base_commit'])
        try:
            try:
                output=self.shell(['docker','run','--name',container,'--label','sweflip.owner=niufang',
                    '--network','none','--cpus','4','--memory','8g','--mount','type=bind,src='+self.payload+',dst=/solution,readonly',
                    '--entrypoint','bash',original['Id'],'-ec',command],timeout=900)
            except Exception as error:
                # docker run can return no stdout/stderr when the container
                # exits during setup. Preserve its own logs and exit metadata
                # before the cleanup below so retries expose the real cause.
                diagnostics=[]
                try:
                    diagnostics.append('docker logs:\n'+self.shell(['docker','logs',container],timeout=120))
                except Exception as log_error:
                    diagnostics.append('docker logs unavailable: '+str(log_error))
                try:
                    diagnostics.append('docker inspect:\n'+self.shell(['docker','inspect','--format',
                        '{{json .State}}',container],timeout=120))
                except Exception as inspect_error:
                    diagnostics.append('docker inspect unavailable: '+str(inspect_error))
                raise RuntimeError(str(error)+'\n'+'\n'.join(diagnostics)) from error
            (self.job/'reference-build.log').write_text(output,encoding='utf-8')
            self.shell(['docker','commit',container,self.reference_image],timeout=180)
        finally:self.shell(['docker','rm','-f',container])
        completed=json.loads(self.shell(['docker','image','inspect',self.reference_image]))[0]
        self.reference_image=completed['Id']
        save(record,dict(host=self.host,original_image=self.row['original_image'],original_image_id=original['Id'],
            original_pinned_image=original['RepoDigests'],reference_image_id=completed['Id'],
            reference_implementation='Unchanged official solution/solve.sh; patch forward and reverse checked',
            original_first_round_start='Original repository at base commit in frozen original image; reference never supplied to solver',
            assembly_network='none',solver_rollout_verified=False))
        from .reference_completion_correction import maybe_correct_reference
        maybe_correct_reference(self)

    def execute(self,action,state='round1',group='upstream',label=None):
        previous=self.reference_image
        if state=='base':
            self.reference_image=json.loads((self.job/'environment.json').read_text())['original_image_id']
        try:
            result=super().execute(action,state,group,label)
            material=getattr(self,'material',None)or {}
            if (action=='test'and group=='upstream'and material.get('assertion_repairs')
                    and material.get('actionlint_diagnostic_semantics_review',{}).get('original_scored_capture')is True
                    and result.get('ok')and not result.get('native_infrastructure_errors')
                    and all(result.get('statuses',{}).get('github.com/rhysd/actionlint.'+node)=='PASSED'for node in [
                        'TestActionPinningDynamicRefMessageContent','TestActionPinningReusableWorkflowDynamicRefMentionsWorkflow'])):
                from .actionlint_diagnostic_semantics_review import review_original_actionlint_diagnostics
                folder=self.job/'execution'/(label or action+'-'+state+'-'+group)
                result=review_original_actionlint_diagnostics(self.job,folder,material,state,
                    self.request.get('assertion_repair_approval',{}))
            from .module_semantics_review import original_module_trace_outcomes
            if (action=='test' and group=='upstream' and material.get('assertion_repairs')
                    and material.get('module_semantics_review',{}).get('original_scored_capture') is True
                    and result.get('ok') and not result.get('native_infrastructure_errors')
                    and all(value=='PASSED' for value in original_module_trace_outcomes(result).values())):
                from .module_semantics_review import review_original_module_traces
                folder=self.job/'execution'/(label or action+'-'+state+'-'+group)
                result=review_original_module_traces(self.job,folder,material,state,
                    self.request.get('assertion_repair_approval',{}))
            if action=='test' and group=='upstream':
                from .module_semantics_review import original_module_trace_score
                trace_score=original_module_trace_score(material,result,image=self.reference_image)
                if trace_score['required']:
                    result=dict(result,original_module_trace_score=trace_score)
                    if trace_score['issues']:
                        result['native_infrastructure_errors']=list(result.get('native_infrastructure_errors') or [])+trace_score['issues']
            return result
        finally:self.reference_image=previous
