"""Finish an interrupted, strictly pre-model official bootstrap in place."""
import json
import subprocess
import time
from pathlib import Path


def finish_bootstrap(root, trial, container_setup):
    assert not (trial/'log/agent_stdout.txt').exists(), 'A model attempt may never be reset'
    assert not (trial/'evaluation/summary.json').exists(), 'Use official resume after bootstrap completes'
    meta=json.loads((trial/'trial_metadata.json').read_text())
    from harness.e2e.repo_config_binding import load_trial_repo_config_binding
    from harness.e2e.runtime_policy_binding import load_trial_runtime_policy_binding
    from harness.e2e.orchestrator import E2EOrchestrator
    repo_binding=load_trial_repo_config_binding(trial,meta)
    runtime_binding=load_trial_runtime_policy_binding(trial,meta)
    from harness.e2e.run_e2e import _activate_runtime_policy
    _activate_runtime_policy(runtime_binding)
    orchestrator=E2EOrchestrator(
        repo_name=meta['repo_name'],milestone_version=meta['milestone_version'],image_name=meta['image'],
        dag_path=Path(meta['dag_path']),srs_root=Path(meta['srs_root']),trial_root=trial,
        workspace_root=Path(meta['workspace_root']),agent_name=meta['agent_name'],model=meta['model'],
        config_path=trial/'e2e_config.yaml',repo_src_dirs=meta['repo_src_dirs'],test_dirs=meta['test_dirs'],
        exclude_patterns=meta['exclude_patterns'],generated_patterns=meta.get('generated_patterns',[]),
        modifiable_test_patterns=meta.get('modifiable_test_patterns',[]),reasoning_effort=meta['reasoning_effort'],
        agent_version=meta['requested_agent_version'],build_failure_fail_closed=meta['build_failure_fail_closed'],
        repo_config_binding=repo_binding,runtime_policy_binding=runtime_binding)
    setup=orchestrator.container_setup
    actual=container_setup.inspect_docker_image_id(setup.container_name,container=True)
    expected=container_setup.inspect_docker_image_id(meta['image'])
    assert actual==expected, 'Existing pre-model container differs from pinned initial image'
    # Verify the tracked source still equals its initial commit. This recovery
    # only runs system setup; it cannot preserve or introduce a solver edit.
    source=subprocess.run(['docker','exec',setup.container_name,'git','-c','safe.directory=/testbed','-C','/testbed','diff','--exit-code','HEAD'],capture_output=True,text=True,timeout=60)
    assert source.returncode==0,source.stderr[-1000:]
    def initialize_existing(extra_mounts=None,force=False):
        setup._verify_bound_runtime_policy_env()
        setup.resolved_image_id=actual
        setup._ensure_python3()
        result=subprocess.run(['docker','exec',setup.container_name,'python3','-c',setup.get_init_script()],capture_output=True,text=True,timeout=600)
        assert result.returncode==0,result.stderr[-2000:]
        setup._wait_for_fakeroot()
        setup.verify_runtime_environment()
    setup.start_container=initialize_existing
    # All history truncation, baseline capture, runtime/network verification,
    # and empty summary creation below are the official pre-agent methods.
    orchestrator.setup_environment(force=True)
    (root/'pre-model-runtime-recovery.json').write_text(json.dumps({
        'finished_unix':time.time(),'model_started_before_repair':False,'model_attempt_reset':False,
        'initial_image_id':actual,'tracked_source_clean':True,'official_bootstrap_completed_in_place':True,
        'baseline_commit':orchestrator._snapshot_baseline_commit},indent=2))
