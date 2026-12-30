"""Explicit evaluator-only cache parity repair for the frozen Cargo harness.

The official policy copies registry/cache alone, while its official closure
uses a vendor redirect (ripgrep) or a full Cargo raw cache (nushell). This
supplement copies only dependency/toolchain paths from the exact captured
agent base image. It changes neither snapshots, tests, source nor scoring.
Results using it must retain this file and the emitted recipe audit.
"""
import copy
import hashlib
import json
import re
import subprocess
from pathlib import Path


def install_cargo_cache_parity(evaluator, audit_dir, repo_name, captured_agent_image_id):
    assert repo_name.startswith(('BurntSushi_ripgrep_', 'nushell_nushell_'))
    audit_dir = Path(audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    original = evaluator.ensure_offline_evaluation_image
    render = evaluator._render_offline_cache_overlay_dockerfile
    probe = subprocess.run(['docker','run','--rm','--network','none','--workdir','/',
        '--entrypoint','rustup','sha256:'+captured_agent_image_id.removeprefix('sha256:'),
        'show','active-toolchain'],capture_output=True,text=True,timeout=60,check=True)
    captured_toolchain = probe.stdout.split()[0]
    assert re.fullmatch(r'[a-zA-Z0-9_.-]+', captured_toolchain)

    def repaired_render(*args, **kwargs):
        recipe = render(*args, **kwargs) + 'ENV CARGO_NET_OFFLINE=true\nENV RUSTUP_TOOLCHAIN='+captured_toolchain+'\n'
        digest = hashlib.sha256(recipe.encode()).hexdigest()
        (audit_dir / (digest + '.Dockerfile')).write_text(recipe)
        return recipe

    def repaired_overlay(**kwargs):
        expected = kwargs.get('expected_closure_image_id', '').removeprefix('sha256:')
        captured = captured_agent_image_id.removeprefix('sha256:')
        assert not expected or expected == captured
        kwargs['expected_closure_image_id'] = captured
        policy = copy.deepcopy(kwargs['quarantine_config'])
        assert policy['cargo_offline'] is True
        previous = copy.deepcopy(policy['closure'])
        # A different ordered recipe produces a new content-addressed overlay
        # instead of reusing v1 overlays retaining a stage-local toolchain ENV.
        paths = ['/usr/local/rustup', '/usr/local/cargo']
        if repo_name.startswith('BurntSushi_ripgrep_'):
            paths.append('/opt/vendor')
        policy['closure']['cache_paths'] = paths
        kwargs['quarantine_config'] = policy
        value = original(**kwargs)
        record = {
            'kind': 'evaluator-only infrastructure supplement',
            'reason': 'official cache-only overlay omits the official closure vendor redirect/index/git cache',
            'original_closure_policy': previous,
            'supplemental_cache_paths': paths,
            'exact_captured_agent_image_id': kwargs['expected_closure_image_id'],
            'milestone_image': kwargs['milestone_image'],
            'effective_image': value[0],
            'effective_image_id': value[3],
            'closure_image_id': value[2],
            'captured_toolchain': captured_toolchain,
            'supplement_version': 2,
            'solver_modified': False, 'snapshot_modified': False,
            'tests_modified': False, 'scoring_modified': False,
        }
        (audit_dir / (kwargs['milestone_id'] + '.json')).write_text(json.dumps(record, indent=2))
        return value

    evaluator._render_offline_cache_overlay_dockerfile = repaired_render
    evaluator.ensure_offline_evaluation_image = repaired_overlay
