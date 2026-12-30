"""Thin deployment adapter; task queue, capture and scoring remain official."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time
import traceback
from urllib.parse import urlsplit


def main():
    preflight_only = '--preflight-only' in sys.argv
    restart_pre_model = '--restart-pre-model' in sys.argv
    finish_pre_model_bootstrap = '--finish-pre-model-bootstrap' in sys.argv
    root, protocol_path, task_id = map(Path, sys.argv[1:4])
    task_id = str(task_id)
    bootstrap = Path(__file__).resolve().parent
    harness = root / 'harness'
    protocol = json.loads(protocol_path.read_text())
    task = next(t for t in protocol['tasks'] if t['id'] == task_id)
    assert protocol['model'] == 'gpt-6-astra'
    assert protocol['reasoning_effort'] == 'high'
    credential_path = root / '.model-credentials.json'
    credentials = json.loads(credential_path.read_text())
    endpoint = urlsplit(credentials['base_url'])
    assert endpoint.scheme == 'https' and endpoint.port in (None,443)
    assert endpoint.hostname == 'sbtunnel.xiaoaojianghu.fun'
    os.environ.update(UNIFIED_API_KEY=credentials['api_key'],
                      UNIFIED_BASE_URL=credentials['base_url'], PYTHONUNBUFFERED='1')
    del credentials
    target = root / 'task'
    os.environ.update(json.loads((target / 'sequence-env.json').read_text()))
    sys.path[:0] = [str(bootstrap / 'deps'), str(harness)]
    ast_bin = bootstrap / 'deps/ast_grep_cli-0.51.3.data/scripts'
    for executable in ast_bin.glob('*'):
        executable.chmod(0o755)
    os.environ['PATH'] = str(ast_bin) + os.pathsep + os.environ['PATH']
    os.chdir(harness)

    from harness.e2e import container_setup, sni_tunnel
    from harness.e2e.agents.codex import CodexFramework
    from harness.e2e.runtime_policy_binding import resolve_runtime_policy, image_for_runtime_policy
    from harness.e2e import evaluator

    # One explicit API endpoint only. Registry domain/CIDR deny policies and
    # the sidecar's ClientHello/SNI validation remain intact.
    host = endpoint.hostname
    original_sni = Path(sni_tunnel.__file__).read_text()
    marker = 'if __name__ == "__main__":'
    assert original_sni.count(marker) == 1
    adapted_sni = original_sni.replace(marker,
        'SNI_TUNNELABLE_DOMAINS = SNI_TUNNELABLE_DOMAINS | frozenset({' + repr(host) + '})\n\n' + marker)
    # Cluster hosts need their existing HTTP CONNECT proxy. TLS remains
    # end-to-end; the pinned ClientHello is checked before the proxy connects.
    connect_call = '''socket.create_connection(
                (self.upstream_host, self.upstream_port),
                timeout=self.handshake_timeout,
            )'''
    assert adapted_sni.count(connect_call) == 1
    adapted_sni = adapted_sni.replace(connect_call,
        '_connect_pinned_proxy(self.upstream_host, self.upstream_port, self.handshake_timeout)')
    proxy_function = '''def _connect_pinned_proxy(host, port, timeout):
    if host != 'sbtunnel.xiaoaojianghu.fun' or port != 443:
        raise OSError('Only the exact model endpoint is permitted')
    connection = socket.create_connection(('10.0.0.4',3128),timeout=timeout)
    connection.sendall(('CONNECT '+host+':443 HTTP/1.1\\r\\nHost: '+host+':443\\r\\n\\r\\n').encode('ascii'))
    headers = bytearray()
    while not headers.endswith(b'\\r\\n\\r\\n') and len(headers) < 16384:
        value=connection.recv(1)
        if not value:raise OSError('Proxy closed CONNECT')
        headers.extend(value)
    if not headers.split(b'\\r\\n',1)[0].startswith(b'HTTP/1.1 200') and not headers.split(b'\\r\\n',1)[0].startswith(b'HTTP/1.0 200'):
        connection.close()
        raise OSError('Proxy rejected pinned CONNECT')
    return connection

'''
    adapted_sni = adapted_sni.replace(marker,proxy_function+marker)
    sidecar_source = root / 'endpoint_sni_tunnel.py'
    sidecar_source.write_text(adapted_sni)
    sni_tunnel.SNI_TUNNELABLE_DOMAINS |= frozenset({host})
    sni_tunnel.__file__ = str(sidecar_source)
    container_setup.WHITELISTED_DOMAINS = [*container_setup.WHITELISTED_DOMAINS, host]
    original_plan = container_setup.tunnel_plan
    def cluster_tunnel_plan(endpoint_url, deny_cidrs):
        if urlsplit(endpoint_url).hostname == host:
            return host
        return original_plan(endpoint_url,deny_cidrs)
    container_setup.tunnel_plan = cluster_tunnel_plan
    original_tls_probe=container_setup.ContainerSetup._tls_handshake_reachable_in_container
    def stable_endpoint_probe(self,connect_host,port,sni,user='fakeroot'):
        attempts=3 if sni==host else 1
        for attempt in range(attempts):
            if original_tls_probe(self,connect_host,port,sni,user):return True
        return False
    container_setup.ContainerSetup._tls_handshake_reachable_in_container=stable_endpoint_probe
    original_registry_probe=container_setup.ContainerSetup._url_reachable_in_container
    def registry_probe_with_host_dns(self,url,user='fakeroot'):
        # Docker's embedded DNS is unavailable on these cluster bridges.
        # Supply the REAL host-resolved IP for registry probes (never a fake
        # blocked IP), then execute the unchanged TCP/CIDR verification.
        import socket
        registry=urlsplit(url).hostname
        denied={d.strip()for d in os.environ.get('SWE_MILESTONE_DENY_DOMAINS','').split(',')if d.strip()}
        if registry in denied:
            address=socket.getaddrinfo(registry,443,socket.AF_INET,socket.SOCK_STREAM)[0][4][0]
            script='''import sys
from pathlib import Path
p=Path('/etc/hosts');host,address=sys.argv[1:]
lines=p.read_text().splitlines()
if not any(host in line.split()[1:]for line in lines if not line.lstrip().startswith('#')):
    with p.open('a')as output:output.write(address+' '+host+'\\n')
'''
            subprocess.run(['docker','exec',self.container_name,'python3','-c',script,registry,address],check=True,
                stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            with (root/'registry-probe-dns.jsonl').open('a')as output:
                output.write(json.dumps({'host':registry,'real_host_resolved_ip':address,'CIDR_deny_verification_unchanged':True})+'\n')
        return original_registry_probe(self,url,user)
    container_setup.ContainerSetup._url_reachable_in_container=registry_probe_with_host_dns
    # Verify the independently executed sidecar also refuses a registry pin.
    invalid = subprocess.run([sys.executable, str(sidecar_source), '--pin', 'registry.npmjs.org',
        '--listen', '127.0.0.1:0', '--upstream', 'registry.npmjs.org:443'], capture_output=True, text=True)
    assert invalid.returncode != 0 and 'not an allowed' in invalid.stderr
    if preflight_only:
        import importlib.util
        import socket
        import ssl
        spec=importlib.util.spec_from_file_location('astra_pinned_tunnel',sidecar_source)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        tunnel=module.SniTunnel(host,host,443)
        port=tunnel.start()
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=20)as sock:
                with ssl.create_default_context().wrap_socket(sock,server_hostname=host)as tls:
                    tls.sendall(('GET /v1/models HTTP/1.1\r\nHost: '+host+'\r\nConnection: close\r\n\r\n').encode())
                    status_line=tls.recv(4096).split(b'\r\n',1)[0].decode()
                    assert '401' in status_line,status_line
            with socket.create_connection(('127.0.0.1',port),timeout=20)as sock:
                try:
                    ssl.create_default_context().wrap_socket(sock,server_hostname='registry.npmjs.org')
                except (ssl.SSLError,ConnectionResetError):pass
                else:raise AssertionError('Registry SNI was accepted')
        finally:tunnel.stop()
        receipt={'endpoint_https_status':status_line,'registry_sni_rejected':True,'paid_model_requests':0}
        (root/'endpoint-preflight.json').write_text(json.dumps(receipt))
        print(json.dumps(receipt))
        return 0

    cli = json.loads((root / 'cli.json').read_text())
    original_mounts = container_setup.ContainerSetup.get_agent_mounts
    def mounts(self):
        return original_mounts(self) + ['-v', cli['codex'] + ':/usr/local/bin/codex:ro',
            '-v', cli['rg'] + ':/usr/local/bin/rg:ro', '--cpus', '16', '--memory', '96g', '--pids-limit', '2048']
    container_setup.ContainerSetup.get_agent_mounts = mounts
    original_ensure_python = container_setup.ContainerSetup._ensure_python3
    def bootstrap_system_tools(self):
        # Host networking requires the approved proxy for apt as well. Scope
        # proxy variables to this bootstrap subprocess; the solver and its
        # package managers never inherit them.
        present = subprocess.run(['docker','exec',self.container_name,'sh','-c',
            'for p in python3 sudo iptables curl; do command -v "$p" >/dev/null || exit 1; done'],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
        if present.returncode == 0:
            return original_ensure_python(self)
        install = container_setup.apt_install_script('python3-minimal sudo iptables curl ca-certificates')
        result = subprocess.run(['docker','exec','-e','http_proxy=http://10.0.0.4:3128',
            '-e','https_proxy=http://10.0.0.4:3128',self.container_name,'/bin/sh','-c',
            'export DEBIAN_FRONTEND=noninteractive\n'+install],capture_output=True,text=True,timeout=600)
        if result.returncode:
            raise RuntimeError('Infrastructure: system tool bootstrap failed: '+result.stderr[-2000:])
        original_ensure_python(self)
    container_setup.ContainerSetup._ensure_python3 = bootstrap_system_tools
    # The pinned adapter appends a string-valued root option after [features].
    # CLI 0.136 correctly rejects that as a non-boolean feature. Keep the same
    # option/value, emitting it before the features table. No prompt/scoring
    # code changes and no extra model request are involved.
    original_init = CodexFramework.get_container_init_script
    def valid_toml_init(self, agent_name):
        script = original_init(self, agent_name)
        needle = "config_lines.append(f'openai_base_url ="
        assert script.count(needle) == 1
        return script.replace(needle, "config_lines.insert(0, f'openai_base_url =")
    CodexFramework.get_container_init_script = valid_toml_init
    original_effort_args = CodexFramework._build_reasoning_effort_args
    def explicit_reasoning(self):
        # Unknown model names otherwise omit the entire reasoning object,
        # even with model_reasoning_effort=high. Verified with a local HTTP
        # stub against this exact CLI release, without a paid model call.
        return original_effort_args(self) + ['-c','model_supports_reasoning_summaries=true',
            '-c','features.enable_request_compression=false']
    CodexFramework._build_reasoning_effort_args = explicit_reasoning
    # Official early-unblock execution does not depend on private scores.
    # Prepare remaining stage images concurrently with the solver, delaying
    # only evaluator image lookup until its exact pinned alias is ready.
    original_resolve_image = evaluator.resolve_image
    def wait_for_pinned_image(image_base):
        image = image_base + ':' + os.environ['SWE_MILESTONE_IMAGE_TAG']
        deadline = time.monotonic()+7200
        waited = False
        while subprocess.run(['docker','image','inspect',image],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
            if not waited:
                print('Waiting for pinned evaluator image: '+image,flush=True)
                waited=True
            if time.monotonic()>deadline:
                raise RuntimeError('Infrastructure: pinned evaluator image preparation timed out: '+image)
            time.sleep(10)
        return original_resolve_image(image_base)
    evaluator.resolve_image = wait_for_pinned_image
    policy = resolve_runtime_policy(task['workspace'], harness)
    assert policy.mode == 'protected'
    workspace = target / 'milestone-data' / task['workspace']
    trial_name = 'astra_high_full_001'
    trial = workspace / 'e2e_trial' / trial_name
    if finish_pre_model_bootstrap:
        from full_milestone_bootstrap_recovery import finish_bootstrap
        finish_bootstrap(root, trial, container_setup)
    argv = ['run_e2e', '--repo-name', task['workspace'], '--image', image_for_runtime_policy(policy),
        '--srs-root', str(workspace/'srs'), '--workspace-root', str(workspace), '--agent', 'codex',
        '--model', protocol['model'], '--reasoning-effort', 'high', '--agent-version', protocol['agent_version'],
        '--timeout', str(protocol['timeout_seconds_per_workspace']), '--trial-name', trial_name,
        '--expected-runtime-policy-sha256', policy.sha256, '--expected-runtime-policy-mode', policy.mode,
        '--fail-closed-build-reports','--skip-testbed-copy']
    if restart_pre_model:
        import shutil
        assert not (trial/'log/agent_stdout.txt').exists(),'Never reset a model attempt'
        history=root/'pre-model-infra-history'/str(int(time.time()))
        history.mkdir(parents=True)
        for name in ['trial_metadata.json','e2e_config.yaml','agent_stats.json','log']:
            source=trial/name
            if source.is_dir():shutil.copytree(source,history/name)
            elif source.exists():shutil.copy2(source,history/name)
        (history/'reason.json').write_text(json.dumps({'reason':'bootstrap stopped before official summary initialization',
            'paid_model_requests':0,'model_attempt_reset':False,'fresh_initial_image_restored':True}))
        argv.append('--force')
    elif (trial/'trial_metadata.json').exists():
        argv = ['run_e2e','--resume-trial',str(trial)]
    manifest = {'model':protocol['model'],'reasoning_effort':'high','agent_version':cli['version'],
        'task_id':task_id,'trial_root':str(trial),'argv':argv[1:],
        'runtime_policy_sha256':policy.sha256,'runtime_policy_mode':policy.mode,
        'endpoint_allowlist_addition':host,'registry_sni_rejected':True,
        'endpoint_transport':'exact-SNI sidecar through existing cluster HTTP CONNECT proxy; TLS unchanged',
        'image_preparation':'solver starts when official base-offline is ready; private evaluator waits for exact pinned stage aliases',
        'cli_config_fix':'emit openai_base_url before [features]; original option and value preserved',
        'reasoning_wire_fix':'model_supports_reasoning_summaries=true; stub verified reasoning.effort=high',
        'original_sni_sha256':hashlib.sha256(original_sni.encode()).hexdigest(),
        'adapter_sni_sha256':hashlib.sha256(adapted_sni.encode()).hexdigest(),
        'solver_mounts':'official agent mounts plus pinned codex/rg binaries only',
        'resource_limits':{'cpus':16,'memory_gib':96,'pids':2048},'started_unix':time.time()}
    (root/'worker-manifest.json').write_text(json.dumps(manifest,indent=2))
    sys.argv = argv
    exit_code = 0
    try:
        runpy.run_module('harness.e2e.run_e2e',run_name='__main__')
    except SystemExit as exc:
        exit_code = exc.code or 0
    except Exception:
        exit_code = 1
        (root/'worker-error.txt').write_text(traceback.format_exc())
        traceback.print_exc()
    finally:
        (root/'worker-exit.json').write_text(json.dumps({'exit_code':exit_code,'finished_unix':time.time()}))
        (root/'status.json').write_text(json.dumps({'status':'trial_process_exited','exit_code':exit_code,
            'trial_root':str(trial),'model':protocol['model'],'reasoning_effort':'high'}))
        # Keep credentials only for a resumable unfinished trial. Terminal
        # collection removes them after inspecting official summary status.
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
