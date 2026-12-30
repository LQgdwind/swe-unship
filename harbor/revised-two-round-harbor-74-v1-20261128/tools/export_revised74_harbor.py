"""Publish the reviewed 74-task revision cohort without construction/inference."""
import collections
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.export_new_benches_harbor import environment, copy, read, save, write, HARBOR_COMMIT
from scripts.watch_fixed_deferral import snapshot
from sweflip.round_revision_export import _delivered_identity

RELEASE = 'revised-two-round-harbor-74-v1-20261128'
VERIFIER = 'sweflip-harbor-verifier:20261128-revised74-v1'
DEST = ROOT / 'releases' / RELEASE
REVIEW = ROOT / 'runs/round2-all-candidates-20261128/user-review-manifest.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def task_config(identity, kind):
    workspace = '/workspace/product' if kind == 'sweeper' else '/app'
    health = '' if kind != 'sweeper' else '''
[environment.healthcheck]
command = "/workspace/task-shell pwd && curl -fsS --max-time 5 http://127.0.0.1:13200/ >/dev/null"
timeout_sec = 15.0
interval_sec = 5.0
retries = 120
'''
    body = f'''schema_version = "1.4"
multi_step_reward_strategy = "mean"
artifacts = []
[task]
name = "sweflip/revised-{identity}"
version = "3.0.0"
description = "Deferred original requirements plus fixed-scope deletion, on the solver's own completion"
[metadata]
source = "{kind}"
logical_task_id = "{identity}"
protocol = "two-round-own-completion"
evaluation_protocol_version = 6
requires_resume_trajectory = true
requires_sweflip_launcher = true
external_cpu_verifier = true
strict_success = "both required rounds pass without exceptions"
[agent]
timeout_sec = 14400.0
network_mode = "no-network"
[environment]
build_timeout_sec = 7200.0
cpus = 6
memory_mb = 16384
storage_mb = 51200
network_mode = "no-network"
workdir = "{workspace}"
{health}
[verifier]
environment_mode = "separate"
network_mode = "public"
timeout_sec = 21600.0
[verifier.environment]
cpus = 2
memory_mb = 4096
storage_mb = 51200
network_mode = "public"
'''
    for phase in (1, 2):
        prefix = f'/tmp/sweflip-round{phase}'
        body += f'''
[[steps]]
name = "round{phase}"
artifacts = ["{prefix}/workspace.tar", "{prefix}/workspace.tar.sha256"]
[steps.verifier]
timeout_sec = 21600.0
[[steps.verifier.collect]]
command = "rm -rf {prefix} && mkdir -p {prefix} && tar -cf {prefix}/workspace.tar -C {workspace} . && cd {prefix} && sha256sum workspace.tar > workspace.tar.sha256"
timeout_sec = 1200.0
'''
    return body


def verified_package_identity(evaluator, expected):
    if _delivered_identity(evaluator) == expected:
        return []
    # A semantic review can create a one-byte admission lock after the native
    # verification identity was recorded. Omit only those runtime locks, and
    # require every remaining byte to reproduce the recorded package digest.
    files = [p for p in evaluator.rglob('*') if p.is_file()
             and not any(v in {'grading-runs','__pycache__'} for v in p.relative_to(evaluator).parts)
             and p.name != 'entrypoint-verification.json' and p.suffix != '.pyc']
    omitted = [p for p in files if p.suffix == '.lock'
               and p.parent.name in {'api-leases','deepswe-api-leases'}
               and p.parent.parent == evaluator/'pipeline/work'
               and p.read_bytes() in {b'',b'0'}]
    digests = {p.relative_to(evaluator).as_posix():sha(p) for p in sorted(files) if p not in omitted}
    actual = hashlib.sha256(json.dumps(digests,sort_keys=True).encode('utf-8')).hexdigest()
    assert actual == expected, 'Sealed native package changed: ' + str(evaluator)
    return [p.relative_to(evaluator/'pipeline').as_posix() for p in omitted]


def pipeline_manifest(source, store, omitted=()):
    result = {}
    for path in sorted(source.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts or path.suffix == '.pyc':
            continue
        if path.relative_to(source).as_posix() in omitted:
            continue
        assert not path.is_symlink(), path
        digest = sha(path)
        target = store / digest
        if not target.exists():
            copy(path, target)
        result[path.relative_to(source).as_posix()] = digest
    return result


def export_one(entry, destination):
    job = Path(entry['job'])
    release = read(job / 'revision-export.json')
    public, evaluator = (Path(release['paths'][k]) for k in ['public', 'evaluator'])
    proof = read(job / 'entrypoint-verification.json')
    assert proof['passed'] is True and release['entrypoint_verified'] is True
    omitted = verified_package_identity(evaluator, proof['identity']['delivered_sha256'])
    row, env = read(evaluator / 'source.json'), read(evaluator / 'reference-environment.json')
    task = destination / 'tasks' / entry['id']
    runtime = read(evaluator / 'runtime-config.json') if row['kind'] == 'sweeper' else None
    environment(task, public, env, runtime_config=runtime)
    files = pipeline_manifest(evaluator / 'pipeline', destination / 'runtime/pipeline-blobs', omitted)
    for phase in (1, 2):
        instruction = public / f'round{phase}/instruction.md'
        assert sha(instruction) == entry[f'round{phase}_sha256']
        step = task / f'steps/round{phase}'
        copy(instruction, step / 'instruction.md')
        private = step / 'tests/private'
        # Top-level sealed evaluator inputs are unchanged. Execution history and
        # the construction-time pipeline are represented separately below.
        for path in evaluator.iterdir():
            if path.is_file():
                copy(path, private / path.name)
        save(private / 'pipeline-files.json', files)
        save(private / 'harbor.json', dict(evaluation_host=env['host'], phase=phase,
             evaluation_protocol_version=6, source_release=public.name))
        write(step / 'tests/test.sh', '#!/bin/bash\nset -euo pipefail\nmkdir -p /root/.ssh\n'
              'cp -R /credentials/ssh/. /root/.ssh/\nchmod -R go-rwx /root/.ssh\n'
              f'exec python3 -m sweflip.harbor_support.grade_revised --phase {phase}\n')
        write(step / 'tests/Dockerfile', f'FROM {VERIFIER}\nCOPY . /tests/\nWORKDIR /opt/sweflip\n')
        save(step / 'tests/docker-compose.yaml', dict(services=dict(main=dict(
            entrypoint=['bash','-c','exec sleep infinity'],
            volumes=['${SWEFLIP_EVAL_SSH_DIR:?Set SWEFLIP_EVAL_SSH_DIR}:/credentials/ssh:ro',
                     '${SWEFLIP_CODEX_PROFILE:?Set SWEFLIP_CODEX_PROFILE}:/credentials/codex:ro'],
            environment=dict(CODEX_HOME='/credentials/codex')))))
    write(task / 'task.toml', task_config(entry['id'], row['kind']))
    save(task / 'provenance/accepted-bindings.json', release['bindings'])
    save(task / 'provenance/native-verification.json', proof)
    save(task / 'provenance/image-checkpoints.json', read(job / 'shared-image-checkpoints.json'))
    return dict(id=entry['id'], source=row['kind'], path='tasks/' + entry['id'],
        release_name=public.name, round1_instruction_sha256=entry['round1_sha256'],
        round2_instruction_sha256=entry['round2_sha256'],
        frozen_pipeline_manifest_sha256=sha(task/'steps/round1/tests/private/pipeline-files.json'),
        original_image_id=env['original_image_id'], evaluation_host=env['host'],
        native_entrypoint_previously_verified=True,
        runtime_admission_locks_omitted=omitted,
        semantic_gates=proof.get('required_semantic_gates',[]))


def main():
    reviewed = read(REVIEW)
    current = snapshot(ROOT/'runs/round2-all-candidates-20261128/candidate-inventory.json', target=None)
    assert {x['id'] for x in current['tasks'] if x['complete']} == {x['id'] for x in reviewed['tasks']}
    assert current['complete'] == 74 and not current['read_errors']
    DEST.mkdir(parents=True, exist_ok=True)
    records = [export_one(entry, DEST) for entry in reviewed['tasks']]
    runtime = DEST/'runtime'
    shutil.copytree(ROOT/'sweflip', runtime/'sweflip', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copytree(ROOT/'work/new-bench-runtime/controller',runtime/'work/new-bench-runtime/controller',
                    dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.pyd','*.dll'))
    # The existing frozen browser runtime has Python, SSH and controller dependencies.
    example = next(x for x in records if x['source']=='sweeper')
    env = read(DEST/example['path']/'steps/round1/tests/private/reference-environment.json')
    base = env['browser_pinned_image'][0]
    write(runtime/'Dockerfile', f'FROM {base}\nCOPY . /opt/sweflip/\n'
          'ENV PYTHONPATH=/opt/sweflip/work/new-bench-runtime/controller:/opt/sweflip\n'
          'ENV SWEFLIP_PIPELINE_STORE=/opt/sweflip/pipeline-blobs\nWORKDIR /opt/sweflip\n')
    for name in ['summarize.py','validate.py','use_cached_images.py']:
        copy(ROOT/'sweflip/harbor_support'/name,DEST/'tools'/name)
    for name in ['test_harbor_revised','test_harbor_aligned','test_harbor_export','test_harbor_agent']:
        copy(ROOT/'tests'/(name+'.py'),DEST/'tools/regression_tests'/(name+'.py'))
    copy(Path(__file__),DEST/'tools/export_revised74_harbor.py')
    for kind,directory in [('e2e','e2e-swe'),('sweeper','sweeper-bench'),('deepswe','deep-swe')]:
        copy(ROOT/'benchmarks'/directory/'LICENSE',DEST/'licenses'/(kind+'-LICENSE'))
    save(DEST/'manifest.json',dict(version='3.0.0',total=74,steps=148,
         source_counts=dict(collections.Counter(x['source'] for x in records)),
         harbor_commit=HARBOR_COMMIT,evaluation_protocol_version=6,tasks=records,
         reviewed_instruction_manifest_sha256=sha(REVIEW),
         excluded_quota_blocked=53,excluded_all_unaccepted=75,
         full_solver_rollouts_during_packaging=0,
         external_cpu_verifier_required=True,
         note='Revised versions of existing logical tasks; not 74 disjoint new benchmarks.'))
    write(DEST/'job.yaml', '''datasets:
  - path: tasks
agents:
  - import_path: sweflip.harbor_support.agent:SWEFlipAgent
    model_name: YOUR_MODEL
    resume_trajectory: true
    kwargs:
      reasoning_effort: medium
environment:
  type: docker
n_concurrent_trials: 1
''')
    write(DEST/'README.md', f'''# SWEFlip 74 revised two round Harbor tasks

This collection contains 74 accepted revised task versions: DeepSWE 4, E2E-SWE 67,
and SWEeper 3. There are 148 native Harbor steps. These are revisions of existing
logical tasks and overlap earlier collections; do not count them as 74 new sources.
All 148 instructions are the exact versions reviewed before publication.

Round 1 solves the revised original request in the original frozen environment,
with specified original requirements deliberately deferred. Round 2 implements
those deferred requirements and removes the fixed accepted deletion scope. It
continues the solver's own working tree and complete conversation. Both rounds
must pass, with missing results or verifier exceptions scored zero.

## Run

Use Linux x86_64, rootful Docker and Compose v2, the original frozen images, and
the configured external SSH CPU evaluation backend. Credentials and image layers
are external dependencies and are not included in Git. The default backend paths
use the existing niufang JuiceFS workspace. An arbitrary fresh machine without
that backend is not sufficient. Harbor is pinned to `{HARBOR_COMMIT}`.

```bash
uv pip install 'git+https://github.com/laude-institute/harbor.git@{HARBOR_COMMIT}'
docker build -t {VERIFIER} runtime
export SWEFLIP_EVAL_SSH_DIR=/absolute/linux/ssh-directory
export SWEFLIP_CODEX_PROFILE=/absolute/codex-profile
export CODEX_HOME="$SWEFLIP_CODEX_PROFILE"
export PYTHONPATH="$PWD/runtime:$PWD/runtime/work/new-bench-runtime/controller${{PYTHONPATH:+:$PYTHONPATH}}"
# Replace YOUR_MODEL in job.yaml before running; this starts paid model inference.
python -m sweflip.harbor_support.run run --config job.yaml
python tools/summarize.py JOB_DIRECTORY
# Deterministic format validation only, with no inference:
python tools/validate.py --release .
python -m unittest discover -s tools/regression_tests
```

Use the supplied launcher and `resume_trajectory`. The launcher transfers the
trusted host-collected round-one workspace to the separate round-two verifier.
The verifier receives SSH and model-review credentials; the solver receives neither.
Some frozen semantic/browser verifications also call the configured model provider
when a real evaluation runs. Packaging and format validation make no model calls.

## Frozen native evaluation

Each task delegates to the exact native evaluator previously verified during
construction. Frozen pipeline files are deduplicated under `runtime/pipeline-blobs`
by SHA-256. The verifier checks every blob and reconstructs that task's original
pipeline before invoking its isolated `grade.py`. It never substitutes the current
pipeline, a reference answer, or another task's round-one completion.

Private tests, construction/reference provenance and approvals are under each
step's separate verifier and `provenance/`; never provide those directories or the
runtime blob store to solving agents. Only the task environment and current step
instruction belong in the solver's workspace.

The 53 quota-blocked candidates and all other unaccepted candidates are excluded.
No construction, model review or full solver trial was rerun for publication.
See `VALIDATION.json`, `FORMAT_VALIDATION.json` and `FILES.sha256` for package checks.

Upstream code, tests and source material retain their original licenses; upstream
benchmark license files are included under `licenses/`.
''')
    print(json.dumps(dict(release=str(DEST),tasks=len(records),steps=148,
          pipeline_blobs=len(list((runtime/'pipeline-blobs').iterdir())))))


if __name__ == '__main__':
    main()
