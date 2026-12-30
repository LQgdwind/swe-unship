"""Filesystem-agent proposal/review for a new construction reference.

This module deliberately has no image-build/application or job-update entry point.
All staging files are outside the live job. Root reviews the adapter first and the
approved proposal separately before any later construction/application stage.
"""
from pathlib import Path
import ast
import hashlib
import json
import re
import shlex
import shutil
import subprocess

from .reference_completion_correction import POLICY, apply_exact_sources, digest, validate_proposal

FORMAT = 'sweflip.filesystem-reference-correction.v1'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def file_identity(path):
    path = Path(path)
    data = path.read_bytes()
    return dict(path=str(path.resolve()), sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))


def _tree(path):
    from .repair_agent import tree_identity
    return tree_identity(path)


def _inspect_image(host, image):
    args = ['docker', 'image', 'inspect', '--format', '{{.Id}}', image]
    result = subprocess.run(['ssh', '-n', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15',
                             host, shlex.join(args)], capture_output=True, text=True, timeout=45,
                            check=True)
    if result.stdout.strip() != image:
        raise ValueError('Immutable reference image inspection differs')


def prepare_workspace(job, workspace, *, original_benchmark, source_audit,
                      prior_proposal=None, authority, comparison_images=None,
                      exporter=None, inspector=None):
    """Export both actual full references read-only, copying all evidence locally.

    authority is an explicit root record, never inferred from a task's rejection.
    No contract-audit-source marker is needed or created.
    """
    from .repair_agent import export_image_source, extract_complete
    job, workspace = Path(job).resolve(), Path(workspace).resolve()
    if workspace == job or workspace.is_relative_to(job):
        raise ValueError('Reference proposal workspace must be outside live job')
    if workspace.exists():
        raise ValueError('Use a fresh isolated proposal workspace; resume only through run_agents')
    env = read(job / 'environment.json')
    authority = json.loads(json.dumps(authority))
    frozen = env.get('frozen_reference_image_id', env['reference_image_id'])
    if (authority.get('authorized_by') != 'root'
            or authority.get('phase') != 'proposal_and_independent_review_only'
            or authority.get('task_id') != job.name
            or authority.get('original_image_id') != env['original_image_id']
            or authority.get('frozen_reference_image_id') != frozen
            or not authority.get('allowed_production_paths')
            or not authority.get('reason')):
        raise ValueError('Exact root proposal-only authority is required')
    benchmark = Path(original_benchmark).resolve()
    if not (benchmark / 'instruction.md').is_file():
        raise ValueError('Complete original benchmark and instruction are required')
    if prior_proposal is None:
        if (authority.get('no_previous_approved_correction') is not True
                or env.get('reference_completion_correction')):
            raise ValueError('No previous correction requires explicit root authority and no existing correction')
    else:
        if authority.get('no_previous_approved_correction') is True:
            raise ValueError('Previous correction contradicts explicit no-previous authority')
        prior = read(prior_proposal)
        validate_proposal(prior, job.name, env)
    comparison_images = dict(comparison_images or {})
    if comparison_images != authority.get('comparison_reference_images', {}):
        raise ValueError('Additional comparison images require exact root-pinned authority')
    for label, image in comparison_images.items():
        if (not re.fullmatch(r'[a-z][a-z0-9-]*', label)
                or label in {'frozen-reference', 'current-reference'}
                or not re.fullmatch(r'sha256:[a-f0-9]{64}', image)):
            raise ValueError('Invalid immutable comparison image label/identity')
    workspace.mkdir(parents=True)
    inputs = workspace / 'inputs'
    inputs.mkdir()
    external = []
    for name in ['environment.json', 'source.json', 'status.json', 'spec.json', 'material.json',
                 'required-repair-issues.json', 'rework-feedback.json', 'rework-result.json']:
        path = job / name
        if path.exists():
            shutil.copy2(path, inputs / name)
            external.append(file_identity(path))
    evidence_inputs = [('source-audit.json', source_audit)]
    if prior_proposal is not None:
        evidence_inputs.append(('prior-proposal.json', prior_proposal))
    else:
        save(inputs / 'previous-correction-policy.json', dict(no_previous_approved_correction=True,
                                                             authority='explicit_root'))
    for name, path in evidence_inputs:
        path = Path(path).resolve()
        shutil.copy2(path, inputs / name)
        external.append(file_identity(path))
    # Ordinary copies: author edits cannot mutate a source through hardlinks.
    shutil.copytree(benchmark, workspace / 'original-benchmark', symlinks=True)
    external_benchmark = dict(path=str(benchmark), tree=_tree(benchmark))
    save(inputs / 'root-authority.json', authority)
    exporter = exporter or export_image_source
    inspector = inspector or _inspect_image
    exports = {}
    row = dict(id=job.name, kind='e2e', host=env['host'])
    for label, image in [('frozen-reference', frozen), ('current-reference', env['reference_image_id']),
                         *comparison_images.items()]:
        inspector(env['host'], image)
        archive = workspace / (label + '.tar.gz')
        exporter(row, image, archive)
        destination = workspace / 'snapshots' / label
        extract_complete(archive, destination)
        exports[label] = dict(image_id=image, archive=file_identity(archive),
                              complete_source_tree=_tree(destination))
    roots = ['inputs', 'original-benchmark', *['snapshots/' + name for name in exports]]
    manifest = dict(format=FORMAT, task_id=job.name, job=str(job), environment=env,
                    authority=authority, external_files=external, external_benchmark=external_benchmark,
                    exports=exports, immutable_trees={name: _tree(workspace / name) for name in roots},
                    prior_correction_present=prior_proposal is not None, agent_prompt_contract='root-obligations-v2',
                    construction_only=True, image_application_authorized=False,
                    acceptance_granted=False, semantic_budget_reset=False)
    save(workspace / 'manifest.json', manifest)
    (workspace / 'scratch').mkdir()
    (workspace / 'AGENTS.md').write_text(
        'Only author files under scratch/. All inputs/, original-benchmark/, snapshots/, manifest.json, '
        'controller code and live job are immutable. Never modify any external file, image, job status, '
        'test, runner, source audit, scope or registry. Read complete actual source. Use scratch copies '
        'for executable probes; Python imports can create cache files. Do not start another model.\n',
        encoding='utf-8')
    return manifest


def verify_workspace(workspace, expected_manifest_sha256):
    workspace = Path(workspace)
    manifest = read(workspace / 'manifest.json')
    if digest(manifest) != expected_manifest_sha256:
        raise ValueError('Immutable reference-correction manifest changed')
    for name, expected in manifest['immutable_trees'].items():
        if _tree(workspace / name) != expected:
            raise ValueError('Immutable reference-correction tree changed: ' + name)
    for expected in manifest['external_files']:
        if file_identity(expected['path']) != expected:
            raise ValueError('Live source evidence drifted: ' + expected['path'])
    original = manifest['external_benchmark']
    if _tree(original['path']) != original['tree']:
        raise ValueError('Original benchmark drifted during proposal')
    for receipt in manifest['exports'].values():
        if file_identity(receipt['archive']['path']) != receipt['archive']:
            raise ValueError('Complete reference archive changed')
    return manifest


def validate_agent_proposal(workspace, proposal, manifest):
    """Check exact frozen preimages, original quotations and preserved prior fix."""
    workspace = Path(workspace)
    validate_proposal(proposal, manifest['task_id'], manifest['environment'])
    allowed = set(manifest['authority']['allowed_production_paths'])
    actual = {patch['path'] for patch in proposal['patches']}
    if not actual <= allowed:
        raise ValueError('Proposal escaped root production-path allowlist')
    original = (workspace / 'original-benchmark/instruction.md').read_text(encoding='utf-8')
    for patch in proposal['patches']:
        quotes = patch.get('original_requirement_quotes')
        if not isinstance(quotes, list) or not quotes or any(not isinstance(q, str) or not q or q not in original for q in quotes):
            raise ValueError('Each patch needs exact original public requirement quotations')
    prior_path = workspace / 'inputs/prior-proposal.json'
    if prior_path.exists():
        if manifest['authority'].get('no_previous_approved_correction') is True:
            raise ValueError('Prior correction contradicts root no-previous authority')
        previous_patches = read(prior_path)['patches']
    else:
        if (manifest['authority'].get('no_previous_approved_correction') is not True
                or manifest['environment'].get('reference_completion_correction')
                or read(workspace / 'inputs/previous-correction-policy.json').get('no_previous_approved_correction') is not True):
            raise ValueError('Missing previous correction lacks explicit no-previous authority')
        previous_patches = []
    for patch in previous_patches:
        candidates = [p for p in proposal['patches'] if p['path'] == patch['path']]
        if len(candidates) != 1 or any(candidates[0].get(k) != patch[k] for k in ['original_sha256', 'old', 'new']):
            raise ValueError('Combined proposal omitted or altered previously approved correction')
    frozen = workspace / 'snapshots/frozen-reference'
    before = {}
    for patch in proposal['patches']:
        path = frozen / patch['path']
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if p.is_relative_to(frozen)):
            raise ValueError('Production patch traverses a source symlink')
        before[patch['path']] = path.read_text(encoding='utf-8')
    after = apply_exact_sources(before, proposal['patches'])
    for label in ['python', 'before_python']:
        code = proposal['controls'].get(label)
        if not isinstance(code, str) or not code.strip():
            raise ValueError('Executable before/after positive-negative control programs required')
        ast.parse(code, filename='reference-controls-' + label)
    return before, after


AUTHOR_SCHEMA = {'type': 'object', 'required': ['proposal_path', 'proposal_sha256', 'evidence'],
                 'properties': {'proposal_path': {'type': 'string'}, 'proposal_sha256': {'type': 'string'},
                                'evidence': {'type': 'array', 'items': {'type': 'string'}}}}
APPROVAL_SCHEMA = {'type': 'object',
                  'required': ['passed', 'original_requirement_grounded', 'patches_minimal',
                               'controls_meaningful', 'proposal_sha256', 'manifest_sha256',
                               'proposed_source_sha256', 'blockers', 'evidence', 'limits'],
                  'properties': {**{k: {'type': 'boolean'} for k in ['passed', 'original_requirement_grounded', 'patches_minimal', 'controls_meaningful']},
                                 **{k: {'type': 'string'} for k in ['proposal_sha256', 'manifest_sha256', 'proposed_source_sha256']},
                                 **{k: {'type': 'array', 'items': {'type': 'string'}} for k in ['blockers', 'evidence', 'limits']}}}


def _recorded_prompt(workspace, label, proposed):
    """Paid old rollouts retain their exact prompt and schema/input identity."""
    path = workspace / 'agent-rollouts' / label / 'prompt.txt'
    return path.read_text(encoding='utf-8') if path.exists() else proposed


def run_agents(workspace, *, expected_manifest_sha256, agent_runner=None):
    """Author and independently review files, stopping before any image action."""
    from .shell_repair_agent import run_shell_agent
    workspace = Path(workspace).resolve()
    manifest = read(workspace / 'manifest.json')
    identity = expected_manifest_sha256
    verify_workspace(workspace, identity)
    runner = agent_runner or run_shell_agent
    prompt = f'''Construct a PROPOSAL ONLY for a separately versioned corrected reference completion.
Read AGENTS.md, manifest.json and EVERY full file needed under inputs/, original-benchmark/,
snapshots/frozen-reference/ and snapshots/current-reference/. Full source is available, not excerpts.
Use the filesystem shell; do not use a text-only endpoint or another model. Read the original full
task, actual source audit findings, current task spec/material, exact root-authority obligations,
and any prior correction. Your exact base
is {manifest['environment'].get('frozen_reference_image_id', manifest['environment']['reference_image_id'])}.
Never stack on a current or comparison image. Preserve every complete previously approved fix
exactly when inputs/prior-proposal.json exists. Otherwise read the explicit no-previous correction
policy; do not invent a prior proposal. Combine only actual original reference obligations listed
in inputs/root-authority.json and grounded by the complete original instructions/source audit.
Write scratch/proposal.json with reference-completion-correction.v1 fields required by
sweflip/reference_completion_correction.py validate_proposal: task_id, exact base_reference_image_id,
original_image_id, authorization, reason, original_requirement_quote, patches, controls.
Each unique production patch must have path, complete frozen original_sha256, unique exact old/new
source anchors, and original_requirement_quotes: an array of verbatim substrings of the original
instruction. Only root allowed_production_paths may change. No source/test/runner/config/spec or
deletion-scope changes outside those proposed production patches. Do not apply anything to snapshots
or external files. Write actual executable controls.python for corrected production behavior plus
scratch isolated negative mutations restoring each defective branch; controls.before_python must
detect the actual frozen defects without hiding setup/import failures. Both programs must exit
nonzero on unexpected outcomes and print a final JSON passed/checks record. Cover adjacent retained
behavior and all actual previous correction controls. Do not claim these programs ran remotely or any release gate
passed unless actual corresponding evidence exists. Native controls run later after root review.
Return a file-delivery report, proposal_sha256 = canonical semantic digest used by digest(proposal),
not a raw file digest. Controller manifest SHA is {identity}. Do not modify it.'''
    author_label = 'reference-correction-author-' + identity[:24]
    prompt = _recorded_prompt(workspace, author_label, prompt)
    delivery = runner(workspace, author_label, prompt, AUTHOR_SCHEMA)
    verify_workspace(workspace, identity)
    delivered = (workspace / delivery['proposal_path']).resolve()
    if (delivered != (workspace / 'scratch/proposal.json').resolve()
            or not delivered.is_relative_to(workspace) or delivered.is_symlink()
            or (workspace / 'scratch').is_symlink()
            or (workspace / 'scratch/proposal.json').is_symlink()):
        raise ValueError('Author may deliver only scratch/proposal.json')
    proposal = read(delivered)
    proposal_sha = digest(proposal)
    if delivery['proposal_sha256'] != proposal_sha:
        raise ValueError('Author proposal delivery identity differs')
    before, after = validate_agent_proposal(workspace, proposal, manifest)
    # Derived exact full pre/postimages are a private reviewer input, not public spec.
    sources = dict(before=before, after=after)
    source_sha = digest(sources)
    save(workspace / 'review-inputs/exact-complete-patch-sources.json', sources)
    save(workspace / 'review-inputs/proposal.json', proposal)
    review_manifest = _tree(workspace / 'review-inputs')
    prompt = f'''Independently APPROVE OR REJECT the proposed construction reference correction.
Use your filesystem shell to read the complete original task, full frozen and current source trees,
all current/source-audit context, previous correction, exact full preimages/postimages in
review-inputs/exact-complete-patch-sources.json and review-inputs/proposal.json. This is independent
review, not author repair. Do not edit proposal, inputs, snapshots, controller, live job or tests.
Only scratch review probes/copies are writable. Reject anything without an existing original public
obligation; no ancillary hidden feature may be invented. Check exact frozen lineage, retention of
every actual previous approved correction (or explicit root no-previous policy), all real original
obligations enumerated in the root authority/source audit, minimal production-only changes,
executable before/after positive controls plus meaningful real-branch negative mutations for every
fix, adjacent behavior, and no exception hiding/fabricated success. Full canonical, before/after
native controls, actual image build/checkpoint and original Flip/release gates are STILL REQUIRED
after root separately approves application. Do not imply acceptance or waived budgets. Report the
exact proposal_sha256={proposal_sha}, manifest_sha256={identity}, and
proposed_source_sha256={source_sha}; bind your verdict to these actual complete files.
Return the required JSON verdict and concrete evidence/limits. Never invoke another model.'''
    review_label = 'reference-correction-review-' + proposal_sha[:24]
    prompt = _recorded_prompt(workspace, review_label, prompt)
    approval = runner(workspace, review_label, prompt, APPROVAL_SCHEMA)
    verify_workspace(workspace, identity)
    if (_tree(workspace / 'review-inputs') != review_manifest or digest(read(delivered)) != proposal_sha):
        raise ValueError('Independent reviewer or concurrent process changed exact proposal inputs')
    if (approval['proposal_sha256'] != proposal_sha or approval['manifest_sha256'] != identity
            or approval['proposed_source_sha256'] != source_sha):
        raise ValueError('Independent approval is not bound to current complete source/proposal')
    save(workspace / 'independent-approval.json', approval)
    passed = all(approval.get(k) is True for k in ['passed', 'original_requirement_grounded', 'patches_minimal', 'controls_meaningful']) and not approval['blockers']
    result = dict(format=FORMAT, status='awaiting_root_application_review' if passed else 'independent_review_rejected',
                  passed=passed, task_id=manifest['task_id'], proposal_sha256=proposal_sha,
                  manifest_sha256=identity, proposed_source_sha256=source_sha,
                  proposal_path=str(delivered), approval_path=str(workspace / 'independent-approval.json'),
                  image_applied=False, acceptance_granted=False, live_job_modified=False,
                  native_before_after_controls_still_required=True,
                  full_canonical_and_release_gates_still_required=True)
    save(workspace / 'proposal-result.json', result)
    return result
