"""Publish solver prose without changing frozen construction evidence."""
import hashlib
import json
from pathlib import Path
import re


def headings(kind):
    return ['Task Description', 'Requirement Changes',
            'New Requirements' if kind == 'milestone' else 'Features to Preserve', 'API Contract']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def instruction_issues(markdown, kind, material=None):
    issues = []
    actual = re.findall(r'^## (.+?)\s*$', markdown, re.M)
    if actual != headings(kind) or re.search(r'^#{1}(?:\s|$)|^#{3,}(?:\s|$)', markdown, re.M):
        issues.append('Exactly the four prescribed level-two headings are required')
    if not markdown.startswith('## Task Description\n'):
        issues.append('The document must start with its first heading')
    for pattern, label in [
        (r'(?i)sha[\s_-]*256|\b[a-f0-9]{40,64}\b', 'Source digest or commit identifier'),
        (r'(?im)^\s*[\{\[]|^\s*"[\w-]+"\s*:', 'Serialized object or array'),
        (r'(?i)\bjsonl\b|```', 'JSONL or fenced source code'),
        (r'(?i)\b(?:P2F|F2P|P2P|oracle|pytest)\b|\b(?:test|evaluation|grading) verifier\b|critical model|test selectors?|native runner|no-op reward', 'Private evaluation protocol'),
        (r'(?i)\b(?:test_files|test_protocol|legacy_p2f|new_f2p|test_plan|test_ids)\b', 'Private schema field'),
    ]:
        if re.search(pattern, markdown):
            issues.append(label)
    # Public production paths and API parameter names may contain "test" in
    # test-framework products. Only exempt exact edited production paths and
    # parameter identifiers inside a qualified, non-test callable signature.
    # Explicit private IDs/filenames are still checked against the raw prose.
    identity_text = markdown
    for edit in (material or {}).get('reference_edits', []):
        path = edit.get('path', '')
        if path and not re.search(r'(?:^|/)(?:tests?|test_[^/]*)/', path) and not Path(path).name.startswith('test_'):
            identity_text = identity_text.replace('`' + path + '`', '`production path`')
    def public_signature(match):
        function, parameters = match.group(1), match.group(2)
        if any(part.startswith('test_') for part in function.split('.')):
            return match.group(0)
        parameters = re.sub(r'\btest_[A-Za-z0-9_]+(?=\s*(?:=|,|$))', 'parameter', parameters)
        return '`' + function + '(' + parameters + ')`'
    identity_text = re.sub(r'`([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)\(([^`\n]*)\)`', public_signature, identity_text)
    if re.search(r'(?i)(?:^|[\s`/.])(?:test_[\w.-]+|[\w.-]+[._]test\.[\w]+)(?:\b|/)', identity_text):
        issues.append('Concrete test identity')
    for group in (material or {}).get('groups', {}).values():
        for case in group.get('tests', []):
            node = case.get('id', '')
            if node and len(node) > 8 and node in markdown:
                issues.append('A private test ID appears in solver prose')
    for name in (material or {}).get('test_files', {}):
        if name in markdown or Path(name).name in markdown:
            issues.append('A private test filename appears in solver prose')
    for case in (material or {}).get('test_manifest', []):
        node = case.get('test_id', '')
        if node and node in markdown:
            issues.append('A private pilot test ID appears in solver prose')
    for name in (material or {}).get('files', {}):
        if name.startswith('tests/') and (name in markdown or Path(name).name in markdown):
            issues.append('A private pilot test filename appears in solver prose')
    for title in headings(kind):
        match = re.search(r'^## ' + re.escape(title) + r'\s*\n(.*?)(?=^## |\Z)', markdown, re.M | re.S)
        if match and len(match.group(1).strip()) < 20:
            issues.append('Empty or placeholder section: ' + title)
    return sorted(set(issues))


AUTHOR = '''Rewrite each accepted private construction spec into the FINAL English instruction.md shown to a coding agent. This is editorial publication, NEVER a new candidate, new source change, or new test. Preserve the exact validated normative scope and all externally observable behaviors exercised by the supplied private tests, expressed as general product requirements rather than leaked test cases. Return {tasks:[{id,markdown}]} with every input id exactly once.
The Markdown must contain exactly FOUR level-two headings, in this order: "## Task Description", "## Requirement Changes", "## Features to Preserve" (use "## New Requirements" for milestone), "## API Contract". No other headings and no title above the first heading. Use concise connected prose and bullets where useful, in the style of a standalone Harbor/DeepSWE coding task. Four sections together should ordinarily use 500-1100 words, scaled to real scope; never drop requirements to meet a word budget.
Describe the task to the solver, not to the dataset author. Remove eligibility, source-instance IDs, commits, digests/SHA256, provenance, generation instructions, test-writing instructions, model reviews, scoring/rewards, reclassification policy, native runners, selectors and evaluation protocols. No JSON/JSONL records, serialized spec objects, or code fences. Do not disclose concrete test names, paths, IDs, counts, fixture input values, expected fixture outputs, assertions, setup or mocks. Production API signatures and production file paths are allowed. Requirements must be described without reproducing the tests that check them. Exact enum/option names, fixed error messages, default values and boundary semantics are allowed ONLY when they are normative API behavior, not merely a chosen test fixture. Do not include implementation recipes, reference edits, or a solution.
Keep all core removals/additions, adjacent preservation and negative boundaries. Resolve old/new statements into an unambiguous final contract. Historical behavior may be described briefly only to explain what is being retired. Never tell the solver to retain old behavior that the task expressly removes. Original-test names are private: translate their retained production behavior into requirements; do not mention their identity. Coverage means that each requirement checked by a test is stated, NOT that the assertion or test data is copied. For milestone put preservation boundaries in Requirement Changes/API Contract and the actual addition in New Requirements. Do not promise untested universals when the source defines a narrower accepted boundary.'''


REVIEW = '''Independently audit FINAL solver-facing Markdown against the accepted private spec and the actual private test source. This is publication review, not candidate generation. Read every normative change, retained boundary, API signature/error/default/ordering detail and test body. Coverage means the requirement checked by the test is described at a semantic level, NOT disclosure of literal test cases. Return {reviews:[{id,passed,all_tested_requirements_described,scope_unchanged,missing_requirements:[string],changed_requirements:[string],leaked_test_information:[string],unsupported_requirements:[string],coverage:[{requirement,public_quote}]}]} for each input id exactly once. Keep coverage to 5-12 semantic requirement themes per task, with short quotes; combine related boundaries without omitting their check.
Require exactly four specified ## headings and English prose, with no hashes/commits, JSON/JSONL, source code fences, test names/paths/IDs/counts, fixture inputs/outputs, assertions, mocks, evaluation/model/scoring details or implementation solution. API signatures and production paths are permitted; exact fixed values/errors may appear when normative product contract, not a literal fixture. Check BOTH DIRECTIONS: every tested REQUIREMENT CHANGE must be covered by the final contract, and the public description must neither broaden nor narrow the validated accepted scope. For a historical test, an unambiguous removal of its entire capability covers the required failure; DO NOT demand a tutorial reproducing every obsolete parsing rule, old return value, or historical fixture assertion. Likewise, existing unchanged functions outside the change can be preserved by a specific API/behavior boundary without enumerating all incidental upstream test cases. Describe explicitly contracted preservation defaults/errors/ordering when needed to distinguish allowed implementations, but do not invent additional obligations from incidental fixture choices. 'Retain function X behavior' can bound an unchanged existing API; 'all tests must pass' is not a behavioral requirement. Preserve genuine additions for milestone. List precise gaps only when the prose permits an implementation that violates a tested REQUIREMENT CHANGE or an explicit retained contract, not merely because it omits incidental old test details. Pass only with no such gaps, scope drift, leakage or unsupported promises. Do not fix or change tests/source/spec.'''

AUTHOR += '''\nPUBLICATION CLARIFICATION: State concrete contractual defaults, return/error types, ordering and negative boundaries; avoid vague phrases when they hide a requirement change. However, deleting an entire capability already covers its obsolete variants: do not reproduce historical fixture results or enumerate obsolete implementation rules merely because private historical tests assert them. Unchanged existing APIs can be named with their retained semantic boundary without restating every upstream assertion. The solver needs the final requirement change and explicit preservation contract, not a reconstruction of our tests. Use additional prose as needed; no arbitrary length cap may erase real requirements. Never print the SHA256 algorithm spelling, even as an unchanged payload field name: say existing checksum field or artifact checksum instead. No digest strings or ancestry identifiers.'''

AUTHOR += '''\nSOURCE CONSISTENCY: Consult the supplied completed production source AND original retained test bodies before elaborating preservation semantics. Never infer bytes support, conversion, backend defaults, error types or return shape from a related helper's behavior. If evidence is missing, retain the precise existing API boundary instead of inventing an expansion. A formatting rewrite cannot add requirements. Report a real private-spec/native-test conflict rather than selecting the more convenient side.'''
REVIEW += '''\nFINAL PUBLICATION GATE: Independently compare every newly explicit preservation claim to completed production source and ORIGINAL retained test bodies, not only generated probes. Read actual bytes/type/error/default/rounds assertions; related APIs can differ. Unsupported expansion during rewriting must fail even when generated probes omit it. Distinguish intentionally retired original tests from retained ones using supplied roles. Check fixture protocol completeness and dependence on removable internal import names. Reference-only success is not evidence that all legal implementations are accepted. If evidence cannot establish a concrete claim, list it under unsupported_requirements; never approve it by paraphrasing the public claim into the coverage map.'''


def review_passed(review):
    return (review.get('passed') is True and review.get('all_tested_requirements_described') is True
            and review.get('scope_unchanged') is True and bool(review.get('coverage'))
            and all(not review.get(key) for key in ['missing_requirements', 'changed_requirements',
                                                   'leaked_test_information', 'unsupported_requirements']))


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def publication_correction_evidence(job):
    """Bind a rejected-publication correction to unchanged validated inputs."""
    job = Path(job)
    path = job / 'publication-correction-evidence.json'
    if not path.exists():
        return None
    evidence = load(path)
    for name in ['spec.json', 'material.json', 'comprehensive-contract-review.json']:
        if evidence.get('file_sha256', {}).get(name) != sha(job / name):
            raise ValueError('Publication correction evidence differs: ' + name)
    rejected = evidence.get('rejected_markdown', '')
    if not rejected or hashlib.sha256(rejected.encode('utf-8')).hexdigest() != evidence.get('rejected_markdown_sha256'):
        raise ValueError('Rejected publication text differs from its correction evidence')
    review = load(job / 'comprehensive-contract-review.json')
    if review.get('verdict') != 'mismatch' or not review.get('findings'):
        raise ValueError('Publication correction requires a concrete independent rejection')
    return dict(**evidence, independent_review=review)
