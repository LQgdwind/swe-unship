"""Prepare a reviewable image-construction dossier; never execute application.

This entry point only writes a new local application workspace. It has no SSH,
Docker, model-call, live-job update, marker creation or acceptance entry point.
"""
from pathlib import Path
import base64
import hashlib
import json
import zlib

from .reference_completion_correction import digest
from .reference_correction_agent import (read, save, file_identity, verify_workspace,
                                        validate_agent_proposal)


def prepare_application_plan(proposal_workspace, application_workspace, root_review_path):
    source, output = Path(proposal_workspace).resolve(), Path(application_workspace).resolve()
    review = read(root_review_path)
    if review.get('passed') is not True or review.get('proposal_approved') is not True:
        raise ValueError('A separately approved exact root proposal review is required')
    manifest = verify_workspace(source, review['manifest_sha256'])
    proposal = read(source / 'scratch/proposal.json')
    approval = read(source / 'independent-approval.json')
    before, after = validate_agent_proposal(source, proposal, manifest)
    if (digest(proposal) != review['proposal_sha256']
            or digest(dict(before=before, after=after)) != review['proposed_source_sha256']
            or any(approval.get(k) != review[k] for k in ['proposal_sha256', 'manifest_sha256', 'proposed_source_sha256'])
            or not all(approval.get(k) is True for k in ['passed', 'original_requirement_grounded', 'patches_minimal', 'controls_meaningful'])
            or approval.get('blockers')):
        raise ValueError('Complete proposal, root review and independent approval bindings differ')
    for name, expected in review.get('exact_evidence', {}).items():
        actual = file_identity(source / name)
        if any(actual[k] != expected[k] for k in ['sha256', 'bytes']):
            raise ValueError('Root-reviewed exact evidence drifted: ' + name)
    live_job = Path(manifest['job']).resolve()
    if (output.exists() or output.is_relative_to(source) or output.is_relative_to(live_job)):
        raise ValueError('Application planning requires a fresh workspace outside proposal/live job')
    output.mkdir(parents=True)
    save(output / 'proposal.json', proposal)
    save(output / 'independent-approval.json', approval)
    save(output / 'root-proposal-review.json', review)
    save(output / 'source-manifest.json', manifest)
    before_tree = manifest['exports']['frozen-reference']['complete_source_tree']
    after_tree = dict(before_tree)
    for path, content in after.items():
        after_tree[path] = hashlib.sha256(content.encode()).hexdigest()
    save(output / 'expected-source-trees.json', dict(before=before_tree, after=after_tree))
    payload = dict(patches=proposal['patches'], before=before_tree, after=after_tree)
    encoded = base64.b64encode(zlib.compress(json.dumps(payload).encode())).decode()
    # The future layer build writes only reviewed source files. Controls execute
    # later in separate disposable containers, never in the committed layer.
    program = '''import base64,hashlib,json,pathlib,zlib
p=json.loads(zlib.decompress(base64.b64decode(PAYLOAD)));root=pathlib.Path('/app')
def tree():
 out={}
 for path in root.rglob('*'):
  rel=path.relative_to(root).as_posix()
  if path.is_symlink():out[rel]='symlink:'+path.readlink().as_posix()
  elif path.is_file():out[rel]=hashlib.sha256(path.read_bytes()).hexdigest()
 return out
assert tree()==p['before'],'complete frozen source tree differs'
for edit in p['patches']:
 target=root/edit['path'];data=target.read_bytes()
 assert not target.is_symlink() and hashlib.sha256(data).hexdigest()==edit['original_sha256'],edit['path']
 old=edit['old'].encode();new=edit['new'].encode()
 assert data.count(old)==1,edit['path']
 target.write_bytes(data.replace(old,new,1))
assert tree()==p['after'],'complete corrected source tree differs'
print(json.dumps(dict(passed=True,source_only_layer=True,changed_paths=[e['path'] for e in p['patches']])))
'''.replace('PAYLOAD', repr(encoded))
    frozen = proposal['base_reference_image_id']
    dockerfile = 'FROM ' + frozen + '\nRUN ' + json.dumps(['python3', '-B', '-c', program]) + '\n'
    (output / 'Dockerfile').write_bytes(dockerfile.encode())
    (output / 'controls-before.py').write_bytes(proposal['controls']['before_python'].encode())
    (output / 'controls-after.py').write_bytes(proposal['controls']['python'].encode())
    plan = dict(format='sweflip.reference-application-plan.v1', status='awaiting_root_entry_and_application_review',
        task_id=manifest['task_id'], proposal_workspace=str(source), application_workspace=str(output),
        proposal_sha256=digest(proposal), manifest_sha256=review['manifest_sha256'],
        proposed_source_sha256=review['proposed_source_sha256'], root_review=file_identity(root_review_path),
        original_image_id=proposal['original_image_id'], base_reference_image_id=frozen,
        host=manifest['environment']['host'], production_paths=[p['path'] for p in proposal['patches']],
        build_inputs={name:file_identity(output / name) for name in ['Dockerfile', 'proposal.json', 'controls-before.py', 'controls-after.py', 'expected-source-trees.json']},
        remote_persistent_directory='/mnt/jfs/home/niufang/sweflip/active-20261127/reference-corrections/' + manifest['task_id'] + '/' + digest(proposal),
        required_execution_stages=[
            'A separately root-reviewed executor must verify every dossier byte and obtain explicit application authority bound to task/proposal/manifest/frozen/original IDs before any image action.',
            'Run ensure_shared_storage with a NEW application-only local job and JFS directory. Inspect frozen immutable image ID/config and full source tree; preserve the old environment and historical references.',
            'Run exact controls-before.py on the frozen image with network disabled/read-only root, writable tmpfs and bound JFS evidence output. Require exit0 and the explicit expected-defect records; import/setup failures never count as defects.',
            'Build the reviewed Dockerfile using network=none from the frozen image; it applies all exact production patches in one new layer and validates the complete before/after source tree. No test, setup, dependency or model command runs in the committed layer.',
            'Inspect new immutable image. Require full /app tree exactly equals expected after tree; runtime Config is unchanged from frozen (Env/Entrypoint/Cmd/WorkingDir/User/Volumes/ports/healthcheck/shell/labels). The only extra filesystem layer may contain reviewed production files and their parent directory metadata; reject any other new/changed files or deletions.',
            'Run exact controls-after.py on the new image with network disabled/read-only root and tmpfs. Require every positive and real-source negative-mutation control. Preserve both stdout/stderr, exact return codes, image/source/program hashes and mount provenance.',
            'Run the complete unchanged original canonical test harness on a separate disposable container from the new image. The original setup.sh/test.sh installation may write only its disposable layer; never commit that test layer. Require the complete expected original test inventory and all passes, with ordinary source/assertion/runtime attestations.',
            'Freeze a construction-only receipt binding proposal/root/independent approval, original/frozen/new image IDs, full source hashes, actual before/after controls, unchanged canonical inventory and successful result. Checkpoint the immutable NEW image with checkpoint_reference_images to JFS runtime-cache/images and verify gzip/hash/receipt.',
            'STOP for root disposition. No live-job/source environment or scope/registry/hold updates occur here. Only a separately authorized successor may use the new reference; its original native/quality/critical/public/final/isolated-export/checkpoint gates remain mandatory.'
        ],
        reusable_functions=['reference_correction_agent.verify_workspace', 'reference_correction_agent.validate_agent_proposal',
            'reference_completion_correction.validate_proposal/apply_exact_sources/digest',
            'repair_agent.export_image_source/extract_complete/tree_identity',
            'new_bench_remote.E2ERemote.shell (new application job only; never prepare_reference/maybe_correct_reference)',
            'shared_storage.ensure_shared_storage/checkpoint_reference_images'],
        prohibited=['No old maybe_correct_reference author/reviewer ordinary model_call.',
            'No fabricated contract-audit-source marker.', 'No stacking on current corrected51f3 image.',
            'No live-job/old artifact/start-image mutation, semantic-budget reset or acceptance grant.'],
        executor_implemented=False, commands_executed=False, image_applied=False,
        live_job_modified=False, acceptance_granted=False)
    save(output / 'application-plan.json', plan)
    return plan
