"""Solve frozen E2E/SWEeper tasks without exposing construction or grading."""
from collections import Counter
import functools
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time
import uuid

from .two_round_trial import Trial, load, save, stamp, request_model, SYSTEM
from .chat_trial import ChatRequester
from .new_bench_remote import E2ERemote
from .new_bench_export import export_paths
from .deepswe_remote import DeepSWERemote
from .sweeper_php_compat import sweeper_adapter
from .sweeper_remote import PORT_BRIDGE, original_container_command

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'runs/sweeper-e2e-two-round-20261115'
SWEEPER_SYSTEM = '''You are a coding agent solving the user's task in an isolated environment. Your only tool is run_shell, which runs in the browser/agent container with working directory /workspace/product. The original product source is mounted there and edits persist. Run product commands through /workspace/task-shell, for example /workspace/task-shell bash -lc 'command'. Playwright and Chromium are available in the agent container, outside task-shell; use Python Playwright to open http://127.0.0.1:13200 and test the visible product. Do not use Docker commands or access any host service. Network access is disabled. Use only installed tools and dependencies; do not fetch external source or known solutions. Do not modify existing tests or commit. The second round continues your own first-round implementation and conversation. Hidden tests and reference answers are unavailable. Proceed with necessary work and finish with a concise explanation.'''
TASK_SHELL_CLIENT = '''#!/usr/bin/env python3
import json,socket,sys
s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
s.connect('/trial-relay/socket')
s.sendall(json.dumps({'argv':sys.argv[1:]}).encode()+b'\\n')
data=s.makefile('rb').readline()
r=json.loads(data)
sys.stdout.write(r['stdout']);sys.stderr.write(r['stderr']);sys.exit(r['exit_code'])
'''


class NewBenchTrial(Trial):
    def __init__(self, batch, task_record, alias, settings):
        self.task = task_record['id']
        self.row = task_record['row']
        self.host = task_record['host']
        self.kind = task_record['kind']
        self.alias = alias
        self.campaign = batch
        self.folder = ROOT / 'runs' / batch / alias / self.task
        self.folder.mkdir(parents=True, exist_ok=True)
        source_campaign = task_record.get('source_campaign')
        source = (ROOT / 'runs' / source_campaign).resolve() if source_campaign else SOURCE
        if source_campaign and (source.parent != (ROOT / 'runs').resolve() or
                not source.name.startswith(('deepswe-two-round-', 'sweeper-e2e-two-round-'))):
            raise ValueError('Trial source must be a frozen benchmark campaign under runs')
        self.private = source / self.task
        self.environment = load(self.private / 'environment.json')
        self.public = export_paths(self.private)[0]
        self.request = load(self.private / 'request.json')
        self.instruction_path = self.public / 'round2/instruction.md'
        self.upstream = self.folder / 'original-task'
        self.upstream.mkdir(exist_ok=True)
        original = (self.public / 'round1/instruction.md').read_bytes()
        (self.upstream / 'instruction.md').write_bytes(original)
        self.container = 'niufang-sweflip-trial-' + batch + '-' + alias + '-' + self.task
        self.product = self.container + '-product'
        self.bridge = self.container + '-bridge'
        from .shared_storage import job_path
        self.remote_root = job_path(batch, alias, self.task)
        self.ssh = ['ssh','-n','-T','-o','BatchMode=yes','-o','ConnectTimeout=15',
                    '-o','ServerAliveInterval=30', self.host]
        self.state = load(self.folder / 'state.json') if (self.folder / 'state.json').exists() else dict(
            task=self.task,host=self.host,model=settings['model'],reasoning_effort=settings['effort'],
            alias=alias,phase=0,history=[],call_count=0,rounds={},started_utc=stamp())
        if (self.state['host'],self.state['model'],self.state['reasoning_effort']) != (
                self.host,settings['model'],settings['effort']):
            raise RuntimeError('Frozen trial settings changed')
        system = SWEEPER_SYSTEM if self.kind == 'sweeper' else SYSTEM
        if settings['protocol'] == 'responses':
            self.request_model = functools.partial(request_model,model=settings['model'],
                                                   effort=settings['effort'],system=system)
        else:
            self.request_model = ChatRequester(settings['model'], system=system)
        if task_record.get('shared_construction_api_capacity'):
            from .api_capacity import api_slot
            requester = self.request_model
            def admitted_request(*args, **kwargs):
                with api_slot(ROOT / 'work/deepswe-api-leases', slots=4):
                    return requester(*args, **kwargs)
            self.request_model = admitted_request
        self.workspace = '/workspace/product' if self.kind == 'sweeper' else '/app'

    def shell(self, argv, timeout=180, check=True):
        from .shared_storage import bounded_docker_logs
        argv=bounded_docker_logs(argv)
        command = self.ssh + [shlex.join(argv)]
        if len(subprocess.list2cmdline(command)) < 26000:
            return super().shell(argv, timeout=timeout, check=check)
        # Windows limits process command lines to 32767 characters. Large
        # solver edits travel as exact shell input instead of argv; this changes
        # neither the pending tool nor the solver's attempt/history.
        command = [arg for arg in self.ssh if arg != '-n'] + ['bash -s']
        result = subprocess.run(command, input='exec ' + shlex.join(argv) + '\n',
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        if check and result.returncode:
            raise RuntimeError('Remote command failed: ' + result.stderr[-6000:])
        return result

    def upload(self, path, destination):
        self.shell(['mkdir','-p',str(Path(destination).parent).replace('\\','/')])
        subprocess.run(['scp','-q',str(path),self.host + ':' + destination],check=True,timeout=180)

    def ensure_image(self, image_id, image):
        actual = self.shell(['docker','image','inspect',image_id],check=False)
        if actual.returncode:
            job = self.folder / 'image-bootstrap'
            job.mkdir(exist_ok=True)
            if self.kind == 'deepswe':
                remote = DeepSWERemote(self.host,job,self.row,self.campaign)
                actual = remote.original_image()
            else:
                remote = E2ERemote(self.host,job,self.row,self.campaign)
                remote.pull(image)
                from .registry_transport import inspect
                actual = inspect(remote,image)
            if actual['Id'] != image_id:
                raise RuntimeError('Original image identity changed')

    def setup(self):
        if self.state.get('container_ready'):
            running = self.shell(['docker','inspect','-f','{{.State.Running}}',self.container]).stdout.strip()
            if running != 'true':
                raise RuntimeError('Saved solver container stopped; never reset its code')
            return
        public_env = load(self.public / 'round1/environment.json')
        if self.kind in {'e2e', 'deepswe'}:
            image = self.environment['original_image_id']
            self.ensure_image(image,public_env['image'])
            extra = []
            for key,value in public_env.get('environment',{}).items():
                extra += ['-e',key + '=' + value]
            if public_env.get('hostname'):
                extra += ['--hostname',public_env['hostname']]
            if public_env.get('cpuset_cpus'):
                extra += ['--cpuset-cpus',public_env['cpuset_cpus']]
            existing=self.shell(['docker','inspect',self.container],check=False)
            if existing.returncode==0:
                info=json.loads(existing.stdout)[0]
                if (self.state['call_count'] or list((self.folder/'calls').glob('*.request.json')) or
                    info['Image']!=image or info['Mounts'] or
                    info['HostConfig']['NetworkMode']!='none' or
                    info['Config'].get('Labels',{}).get('sweflip.trial')!=self.campaign):
                    raise RuntimeError('Refusing to adopt an unverified existing solver environment')
                # Earlier startup validation incorrectly required /app to be
                # empty. Some originals contain dictionary/Unicode input data.
                # Before any model call, compare all existing workspace bytes
                # against an independent untouched original-image container.
                manifest_script='''import hashlib,json,os,pathlib
root=pathlib.Path('/app'); records={}
for base,dirs,names in os.walk(root):
 for name in dirs+names:
  p=pathlib.Path(base)/name; key=str(p.relative_to(root))
  records[key]=['link',os.readlink(p)] if p.is_symlink() else ['dir'] if p.is_dir() else ['file',hashlib.sha256(p.read_bytes()).hexdigest()]
print(json.dumps(records,sort_keys=True))'''
                actual=self.shell(['docker','exec',self.container,'python3','-c',manifest_script],timeout=300).stdout
                pristine=self.shell(['docker','run','--rm','--network','none','--entrypoint','python3',image,'-c',manifest_script],timeout=300).stdout
                if json.loads(actual)!=json.loads(pristine):
                    raise RuntimeError('Pre-model workspace differs from original image')
                save(self.folder/'setup-recovery.json',dict(reason='Original image has preseeded input data',
                    exact_original_workspace_verified=True,model_calls_before_recovery=0,updated_utc=stamp()))
            else:
                self.shell(['docker','run','-d','--init','--name',self.container,'--network','none',
                    '--label','sweflip.owner=niufang','--label','sweflip.trial='+self.campaign,
                    '--cpus','6','--memory','16g','--pids-limit','1024',*extra,
                    '-w','/app','--entrypoint','bash',image,'-c','exec sleep infinity'])
            listing = self.shell(['docker','exec',self.container,'bash','-c',
                                 'find /app -mindepth 1 -maxdepth 1 -printf "%f\\n"']).stdout
            self.state['original_workspace_entries']=listing.splitlines()
            if self.kind == 'deepswe':
                revision = self.shell(['docker','exec',self.container,'git','-c','safe.directory=/app',
                    '-C','/app','rev-parse','HEAD']).stdout.strip()
                if revision != self.row['base_commit']:
                    raise RuntimeError('DeepSWE solver did not start from original base commit')
                self.state['base_commit'] = revision
        else:
            self.ensure_image(self.environment['prediction_image_id'],public_env['product_image'])
            self.ensure_image(self.environment['agent_image_id'],public_env['agent_image'])
            source = self.remote_root + '/solver-source'
            self.shell(['mkdir','-p',source])
            archive = self.public / 'round1/original-checkout.tar.gz'
            destination = self.remote_root + '/original-checkout.tar.gz'
            self.upload(archive,destination)
            self.shell(['tar','-xzf',destination,'-C',source])
            actual = self.shell(['git','-C',source,'rev-parse','HEAD']).stdout.strip()
            if actual != public_env['source_revision']:
                raise RuntimeError('Original checkout revision differs')
            runtime = load(ROOT / 'tasks/new_benches' / self.task / 'evaluator/runtime-config.json')
            entry,command = original_container_command(dict(Entrypoint=runtime['entrypoint'],Cmd=runtime['command']))
            self.shell(['docker','run','-d','--name',self.product,'--network','none',
                '--label','sweflip.owner=niufang','--label','sweflip.trial='+self.campaign,
                '-e','GIT_CONFIG_COUNT=1','-e','GIT_CONFIG_KEY_0=safe.directory',
                '-e','GIT_CONFIG_VALUE_0=/workspace/product',
                '--cpus','6','--memory','16g','--pids-limit','1024',
                '--mount','type=bind,src='+source+',dst=/workspace/product',
                *entry,self.environment['prediction_image_id'],*command])
            self.shell(['docker','exec','-d','-e','HOST=0.0.0.0','-e','PORT=3000','-e','BROWSER=none',
                self.product,'bash','-lc','cd /workspace/product && product-yarn start >/tmp/solver-product.log 2>&1'])
            relay = self.remote_root + '/task-relay'
            self.shell(['mkdir','-p',relay])
            self.upload(ROOT/'sweflip/trial_task_shell.py',self.remote_root+'/task-relay-server.py')
            client = self.folder/'task-shell'
            client.write_text(TASK_SHELL_CLIENT,encoding='utf-8',newline='\n')
            self.upload(client,self.remote_root+'/task-shell')
            self.shell(['chmod','755',self.remote_root+'/task-shell'])
            relay_command = shlex.join(['python3',self.remote_root+'/task-relay-server.py',
                '--socket',relay+'/socket','--product',self.product])
            pid = self.shell(['bash','-c','nohup '+relay_command+' >'+shlex.quote(self.remote_root+'/relay.log')+
                ' 2>&1 </dev/null & echo $!']).stdout.strip()
            self.state['relay_pid'] = int(pid)
            self.shell(['docker','run','-d','--init','--name',self.container,
                '--network','container:'+self.product,'--label','sweflip.owner=niufang',
                '-e','GIT_CONFIG_COUNT=1','-e','GIT_CONFIG_KEY_0=safe.directory',
                '-e','GIT_CONFIG_VALUE_0=/workspace/product',
                '--cpus','4','--memory','8g','--pids-limit','1024',
                '--mount','type=bind,src='+source+',dst=/workspace/product',
                '--mount','type=bind,src='+relay+',dst=/trial-relay',
                '--mount','type=bind,src='+self.remote_root+'/task-shell,dst=/workspace/task-shell,readonly',
                '-w','/workspace/product','--entrypoint','bash',self.environment['agent_image_id'],
                '-c','exec sleep infinity'])
            self.shell(['docker','run','-d','--name',self.bridge,'--network','container:'+self.product,
                '--label','sweflip.owner=niufang','--cpus','1','--memory','128m',
                '--entrypoint','python3',self.environment['agent_image_id'],'-c',PORT_BRIDGE])
            self.shell(['docker','exec',self.container,'bash','-c',
                'for i in $(seq 1 120); do code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 http://127.0.0.1:13200/ || true); '
                'if [ "$code" != 000 ] && [ "$code" -lt 500 ]; then exit 0; fi; sleep 3; done; exit 1'],timeout=650)
            self.shell(['docker','exec',self.container,'/workspace/task-shell','pwd'])
        self.state.update(container_ready=True,original_image=self.environment['original_image_id'])
        save(self.folder/'starting-state.json',dict(kind=self.kind,host=self.host,container=self.container,
            original_start=True,reference_applied=False,private_tests_mounted=False,credentials_uploaded=False,
            original_environment=public_env,source_revision=public_env.get('source_revision'),
            task_shell='Narrow Unix socket relay pinned to this product only; no Docker socket' if self.kind=='sweeper' else None))
        self.checkpoint()

    def tool(self,call):
        if call.get('name') != 'run_shell':
            return dict(exit_code=127,output='Unknown tool. Only run_shell is available.')
        try:
            args=json.loads(call['arguments'])
            if not isinstance(args,dict) or not isinstance(args.get('command'),str):
                raise ValueError('Expected an object containing a string command')
        except (ValueError,TypeError) as error:
            return dict(exit_code=2,output='Invalid run_shell arguments; command was not executed: '+str(error))
        timeout=max(1,min(120,int(args.get('timeout_seconds',60))))
        try:
            result=self.shell(['docker','exec','-w',self.workspace,self.container,'timeout',str(timeout),
                'bash','-c',args['command']],timeout=timeout+35,check=False)
            # Keep the pending tool checkpoint intact when Docker cannot run
            # it. Feeding daemon failures back to the solver wastes inference
            # and consumes its task budget while the workspace is unavailable.
            daemon_error=result.stderr.strip()
            if (result.returncode and daemon_error.startswith('Error response from daemon: ')
                    and (' is not running' in daemon_error or 'No such container:' in daemon_error)):
                raise RuntimeError('Solver container unavailable; restore the same container and resume the pending tool: '+daemon_error)
            output=result.stdout+('\nSTDERR:\n'+result.stderr if result.stderr else '')
            if len(output)>24000:
                output=output[:16000]+'\n[output truncated]\n'+output[-8000:]
            return dict(exit_code=result.returncode,output=output)
        except subprocess.TimeoutExpired:
            return dict(exit_code=124,output='Tool transport timed out; inspect command effects before retrying.')

    def snapshot(self,phase):
        stage=self.state['rounds'][str(phase)]
        if stage.get('snapshot'):
            return stage['snapshot']
        namespace=hashlib.sha256(self.campaign.encode()).hexdigest()[:10]
        tag='niufang-sweflip-trial:'+self.alias+'-'+self.task+'-r'+str(phase)+'-'+namespace
        if self.kind in {'e2e','deepswe'}:
            image=self.shell(['docker','commit',self.container,tag],timeout=300).stdout.strip()
        else:
            # Bind-mounted source is not in docker commit. Freeze only the
            # solver's actual workspace into a new original product image.
            workspace=self.remote_root+'/round'+str(phase)+'-source'
            self.shell(['mkdir','-p',workspace])
            # Cargo can create root-owned 0600 lockfiles in the bind mount.
            # Let Docker read the exact live workspace; the SSH user need not
            # read privileged build files or change the solver's permissions.
            self.shell(['docker','cp',self.product+':/workspace/product/.',workspace+'/'],timeout=300)
            frozen=self.product+'-snapshot-'+str(phase)
            self.shell(['docker','run','-d','--name',frozen,'--network','none','--label','sweflip.owner=niufang',
                '--entrypoint','bash',self.environment['prediction_image_id'],'-c','exec sleep infinity'])
            try:
                self.shell(['docker','exec',frozen,'mkdir','-p','/workspace/product'])
                self.shell(['docker','exec',frozen,'bash','-c',
                    'find /workspace/product -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +'])
                self.shell(['docker','cp',workspace+'/.',frozen+':/workspace/product'],timeout=300)
                image=self.shell(['docker','commit',frozen,tag],timeout=300).stdout.strip()
            finally:
                self.shell(['docker','rm','-f',frozen])
            diff=self.shell(['git','-c','safe.directory='+workspace,'-C',workspace,'diff','--binary','HEAD'],timeout=120).stdout
            (self.folder/f'round{phase}.tracked.patch').write_text(diff,encoding='utf-8')
        stage.update(snapshot=image,snapshot_tag=tag,snapshot_utc=stamp())
        self.checkpoint()
        return image

    def evaluate(self,phase,image):
        from .reference_completion_correction import packaged_correction_metadata
        reference_correction=packaged_correction_metadata(self.private,self.environment)
        stage=self.state['rounds'][str(phase)]
        if stage.get('evaluation_complete'):
            from .artifact_contract_evidence import requires_feral_artifact_review
            from .source_cleanup_review import requires_cleanup_review
            from .module_semantics_review import requires_module_semantics
            from .pest_semantics_review import requires_pest_semantics
            from .pysmt_cnf_semantics_review import requires_pysmt_cnf_semantics
            from .openapi_unknown_semantics_review import requires_openapi_unknown_semantics
            from .beaker_hmac_semantics_review import requires_beaker_hmac_semantics
            from .mongita_boundary_semantics_review import requires_mongita_boundary_semantics
            from .invoke_call_semantics_review import requires_invoke_call_semantics
            from .actionlint_diagnostic_semantics_review import requires_actionlint_diagnostic_semantics
            from .mobly_barrier_semantics_review import requires_mobly_barrier_semantics
            prior=load(self.folder/f'round{phase}.evaluation.json')
            material=load(self.private/'material.json')
            from .module_semantics_review import original_module_trace_score
            prior_trace=original_module_trace_score(material,{'original_module_trace_meaning_review':
                prior.get('original_semantic_reviews',{}).get('module_trace',{}).get('receipt')},image=image)
            original_score_current=(not prior_trace['required'] or (not prior_trace['issues']
                and (prior_trace['passed'] or prior.get('passed') is False)))
            if (original_score_current and prior.get('reference_completion_correction')==reference_correction and (phase!=2 or ((not requires_feral_artifact_review(material)
                    or prior.get('artifact_contract_review') is not None)
                    and (not requires_cleanup_review(material) or (prior.get('source_cleanup_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_module_semantics(material) or (prior.get('module_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_pest_semantics(material) or (prior.get('pest_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_pysmt_cnf_semantics(material) or (prior.get('pysmt_cnf_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_mongita_boundary_semantics(material) or (prior.get('mongita_boundary_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_invoke_call_semantics(material) or (prior.get('invoke_call_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_mobly_barrier_semantics(material) or (prior.get('mobly_barrier_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_actionlint_diagnostic_semantics(material) or (prior.get('actionlint_diagnostic_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_beaker_hmac_semantics(material) or (prior.get('beaker_hmac_semantics_review') or {}).get('round1_semantics_required') is False)
                    and (not requires_openapi_unknown_semantics(material) or (prior.get('openapi_unknown_semantics_review') or {}).get('round1_semantics_required') is False)))):
                return
        if self.kind=='sweeper':
            image=self.sweeper_evaluation_image(phase,image)
        folder=self.folder/('round'+str(phase)+'-evaluation')
        folder.mkdir(exist_ok=True)
        save(folder/'request.json',self.request)
        save(folder/'environment.json',self.environment)
        adapter = sweeper_adapter(self.row) if self.kind=='sweeper' else DeepSWERemote if self.kind=='deepswe' else E2ERemote
        remote=adapter(
            self.host,folder,self.row,self.campaign+'-evaluation-'+self.alias+'-'+self.task)
        remote.request['controller_runtime_original_image_id']=self.environment['original_image_id']
        if self.kind=='e2e':
            # Original test.sh continues after a missing/failed setup.sh.
            # Probe grading must follow that behavior on solver-created code.
            remote.request['trial_probe_setup_follow_official_driver']=True
        remote.reference_image=image
        remote.base_image=image
        if self.kind=='sweeper':
            runtime=load(getattr(self,'runtime_config_path',None) or
                         export_paths(self.private)[1]/'evaluator/runtime-config.json')
            remote.original_runtime_config=dict(Entrypoint=runtime['entrypoint'],Cmd=runtime['command'])
            remote.browser_image=self.environment['browser_image_id']
            remote.request['trial_solver_snapshot']=True
        material=load(self.private/'material.json')
        remote.request['enable_reviewed_subcase_retirements'] = phase == 2
        hidden=dict(material,reference_edits=[],reference_create_files={},reference_delete_files=[])
        from .assertion_repairs import bind_exported_assertion_approval
        bind_exported_assertion_approval(remote,self.private,hidden)
        remote.sync(hidden)
        baseline=load(self.private/'baseline.json')['runs']['round1']['statuses']
        retired=set(load(self.private/'validated-review.json').get('retired_upstream',[]))
        expected={'upstream':sorted(set(baseline)-(retired if phase==2 else set()))}
        expected.update({g:[t['id'] for t in material['groups'][g]['tests']]
                         for g in ['legacy_p2f','new_f2p','p2p']})
        records={}
        upstream_native={}
        for group in ['upstream','legacy_p2f','new_f2p','p2p']:
            result=remote.execute('test','round1',group,'solver-'+group)
            if group=='upstream':upstream_native=result
            statuses=result.get('statuses',{})
            desired='FAILED' if (group=='legacy_p2f' and phase==2 or group=='new_f2p' and phase==1) else 'PASSED'
            wrong={name:statuses.get(name,'MISSING') for name in expected[group] if statuses.get(name)!=desired}
            infrastructure=result.get('native_infrastructure_errors') or result.get('error')
            records[group]=dict(passed=result.get('ok') is True and not infrastructure and not wrong,
                expected=len(expected[group]),desired=desired,
                counts=dict(Counter(statuses.get(name,'MISSING') for name in expected[group])),failures=wrong,
                infrastructure_errors=infrastructure)
            save(folder/'partial-summary.json',records)
            print(json.dumps(dict(event='evaluation',model=self.alias,task=self.task,round=phase,
                group=group,passed=records[group]['passed'],counts=records[group]['counts'])),flush=True)
        required=['upstream'] if phase==1 else ['new_f2p','p2p','upstream']
        summary=dict(round=phase,passed=all(records[g]['passed'] for g in required),groups=records,
            trial_evaluation_protocol_version=3,
            assertion_contract_corrected=bool(material.get('assertion_repairs')),
            evaluation_protocol_corrected=bool(remote.request.get('evaluation_build_gate')),
            reference_completion_corrected=bool(reference_correction),reference_completion_correction=reference_correction,
            original_benchmark_score_equivalent=not bool(material.get('assertion_repairs') or remote.request.get('evaluation_build_gate') or reference_correction),
            snapshot=image,reference_implementation_applied=False,private_evaluation_feedback_given_to_solver=False,
            updated_utc=stamp())
        from .module_semantics_review import original_module_trace_score
        original_trace=original_module_trace_score(material,upstream_native,image=image)
        if original_trace['required']:
            summary['original_semantic_reviews']={'module_trace':original_trace}
            summary['passed']=summary['passed'] and original_trace['passed']
        if phase==2:
            from .artifact_contract_evidence import requires_feral_artifact_review,solver_feral_artifact_review
            if requires_feral_artifact_review(material):
                try:
                    artifact=solver_feral_artifact_review(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round1_image=self.state['rounds']['1']['snapshot'],round2_image=image)
                except (ValueError,OSError) as error:
                    artifact=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['artifact_contract_review']=artifact
                summary['passed']=summary['passed'] and artifact.get('passed') is True
            from .source_cleanup_review import requires_cleanup_review,review_cleanup_sources
            if requires_cleanup_review(material):
                try:
                    cleanup=review_cleanup_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    cleanup=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['source_cleanup_review']=cleanup
                summary['passed']=summary['passed'] and cleanup.get('passed') is True
            from .module_semantics_review import requires_module_semantics,review_module_sources
            if requires_module_semantics(material):
                try:
                    module_review=review_module_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    module_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['module_semantics_review']=module_review
                summary['passed']=summary['passed'] and module_review.get('passed') is True
            from .pest_semantics_review import requires_pest_semantics,review_pest_sources
            if requires_pest_semantics(material):
                try:
                    pest_review=review_pest_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    pest_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['pest_semantics_review']=pest_review
                summary['passed']=summary['passed'] and pest_review.get('passed') is True
            from .pysmt_cnf_semantics_review import requires_pysmt_cnf_semantics,review_pysmt_cnf_sources
            if requires_pysmt_cnf_semantics(material):
                try:
                    cnf_review=review_pysmt_cnf_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    cnf_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['pysmt_cnf_semantics_review']=cnf_review
                summary['passed']=summary['passed'] and cnf_review.get('passed') is True
            from .mongita_boundary_semantics_review import requires_mongita_boundary_semantics,review_mongita_boundary_sources
            if requires_mongita_boundary_semantics(material):
                try:
                    mongita_review=review_mongita_boundary_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    mongita_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['mongita_boundary_semantics_review']=mongita_review
                summary['passed']=summary['passed'] and mongita_review.get('passed') is True
            from .invoke_call_semantics_review import requires_invoke_call_semantics,review_invoke_call_sources
            if requires_invoke_call_semantics(material):
                try:
                    invoke_review=review_invoke_call_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    invoke_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['invoke_call_semantics_review']=invoke_review
                summary['passed']=summary['passed'] and invoke_review.get('passed') is True
            from .mobly_barrier_semantics_review import requires_mobly_barrier_semantics,review_mobly_barrier_sources
            if requires_mobly_barrier_semantics(material):
                try:
                    mobly_review=review_mobly_barrier_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    mobly_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['mobly_barrier_semantics_review']=mobly_review
                summary['passed']=summary['passed'] and mobly_review.get('passed') is True
            from .actionlint_diagnostic_semantics_review import requires_actionlint_diagnostic_semantics,review_actionlint_diagnostics
            if requires_actionlint_diagnostic_semantics(material):
                try:
                    actionlint_review=review_actionlint_diagnostics(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    actionlint_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['actionlint_diagnostic_semantics_review']=actionlint_review
                summary['passed']=summary['passed'] and actionlint_review.get('passed') is True
            from .beaker_hmac_semantics_review import requires_beaker_hmac_semantics,review_beaker_hmac_sources
            if requires_beaker_hmac_semantics(material):
                try:
                    beaker_review=review_beaker_hmac_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    beaker_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['beaker_hmac_semantics_review']=beaker_review
                summary['passed']=summary['passed'] and beaker_review.get('passed') is True
            from .openapi_unknown_semantics_review import requires_openapi_unknown_semantics,review_openapi_unknown_sources
            if requires_openapi_unknown_semantics(material):
                try:
                    openapi_review=review_openapi_unknown_sources(folder,
                        {'original_task':(self.upstream/'instruction.md').read_text(encoding='utf-8')},
                        load(self.private/'spec.json'),material,
                        self.folder/'round1-evaluation/execution/solver-p2p',folder/'execution/solver-p2p',
                        round2_native_state='round1',round1_semantics_required=False)
                except (ValueError,OSError) as error:
                    openapi_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
                summary['openapi_unknown_semantics_review']=openapi_review
                summary['passed']=summary['passed'] and openapi_review.get('passed') is True
        save(self.folder/f'round{phase}.evaluation.json',summary)
        stage.update(evaluation_complete=True,passed=summary['passed'])
        self.checkpoint()

    def sweeper_evaluation_image(self,phase,solver_image):
        """Use official evaluator runtime with the exact frozen solver source.

        Prediction wrappers intentionally differ from evaluation wrappers (for
        example, Dufs prediction serves no private fixture files). Never grade
        on those wrappers, and never copy reference product source.
        """
        record=self.folder/f'round{phase}.evaluation-image.json'
        if record.exists():
            saved=load(record)
            if saved['solver_image']!=solver_image:
                raise RuntimeError('Frozen solver snapshot changed')
            return saved['evaluation_image']
        original=self.environment['original_image_id']
        self.ensure_image(original,self.environment['original_pinned_image'][0])
        source=self.remote_root+f'/round{phase}-evaluation-source'
        self.shell(['mkdir','-p',source])
        carrier=self.product+f'-eval-source-{phase}'
        target=self.product+f'-eval-snapshot-{phase}'
        try:
            self.shell(['docker','create','--name',carrier,'--network','none',
                '--entrypoint','bash',solver_image,'-c','true'])
            self.shell(['docker','cp',carrier+':/workspace/product/.',source+'/'],timeout=300)
            self.shell(['docker','run','-d','--name',target,'--network','none',
                '--label','sweflip.owner=niufang','--entrypoint','bash',original,'-c','exec sleep infinity'])
            self.shell(['docker','exec',target,'bash','-c',
                'mkdir -p /workspace/product && find /workspace/product -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +'])
            self.shell(['docker','cp',source+'/.',target+':/workspace/product'],timeout=300)
            tag=f'niufang-sweflip-trial:{self.alias}-{self.task}-r{phase}-20261116-eval'
            image=self.shell(['docker','commit',target,tag],timeout=300).stdout.strip()
            save(record,dict(solver_image=solver_image,evaluation_image=image,original_evaluation_image=original,
                source='Exact /workspace/product from frozen solver snapshot',
                reference_source_applied=False,updated_utc=stamp()))
            return image
        finally:
            for name in [carrier,target]:
                self.shell(['docker','rm','-f',name],check=False)

    def run(self):
        if self.state.get('complete'):
            return self.state
        self.setup()
        # Finish both solver rounds before evaluating either. No hidden
        # feedback, evaluator state or generated probe enters solver history.
        for phase in [1,2]:
            self.solve(phase)
            self.snapshot(phase)
        for phase in [1,2]:
            self.evaluate(phase,self.state['rounds'][str(phase)]['snapshot'])
        self.state['complete']=True
        self.measure_transitions()
        self.checkpoint()
        for name in [self.container]+([self.bridge,self.product] if self.kind=='sweeper' else []):
            self.shell(['docker','stop',name],timeout=60,check=False)
        if self.state.get('relay_pid'):
            self.shell(['kill',str(self.state['relay_pid'])],check=False)
        return self.state
