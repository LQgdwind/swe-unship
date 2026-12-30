"""Review actual CNF structural output growth without tightening its bound."""
import hashlib
import io
import json
import os
from pathlib import Path
import tokenize

POLICY = 'pysmt_cnf_structural_output_semantics_v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_pysmt_cnf_semantics(material):
    return material.get('pysmt_cnf_semantics_review', {}).get('policy') == POLICY


def collect_pysmt_cnf_source(request, result, *, state, group, app=Path('/app')):
    if request.get('pysmt_cnf_semantics_review_policy') != POLICY or group != 'p2p':
        return None
    app = Path(app).resolve()
    files, omitted = {}, []
    # Module names and installation layouts are not part of the public API.
    # Include test-named/build/dependency paths too: production may legally
    # delegate into them. Follow links, recording aliases while pruning only
    # directory cycles, rather than permanently withholding reachable code.
    visited = {}
    for directory, dirs, names in os.walk(app, followlinks=True):
        resolved = str(Path(directory).resolve())
        relative = Path(directory).relative_to(app).as_posix()
        if resolved in visited:
            omitted.append(dict(path=relative, reason='directory alias already collected',
                collected_as=visited[resolved], not_assumed_irrelevant=True))
            dirs[:] = []
            continue
        visited[resolved] = relative
        for name in names:
            p = Path(directory) / name
            if not p.is_file():
                omitted.append(dict(path=p.relative_to(app).as_posix(),
                    reason='nonregular filesystem entry; source availability unresolved if reachable',
                    not_assumed_irrelevant=True))
                continue
            raw = p.read_bytes()
            # Python's declared encoding, including a UTF-8 BOM, is legal
            # implementation representation. Preserve exact original bytes in
            # the receipt instead of requiring a UTF-8 source layout.
            encoding_error = None
            try:
                encoding = tokenize.detect_encoding(io.BytesIO(raw).readline)[0]
                text = raw.decode(encoding)
            except (SyntaxError, UnicodeError, LookupError) as error:
                # A helper may have any suffix or be decoded/decompressed by
                # its caller. Inventory every regular file losslessly; binary
                # resources are available on demand too, never assumed code.
                encoding, text = 'latin-1', raw.decode('latin-1')
                encoding_error = str(error)
            files[p.relative_to(app).as_posix()] = dict(content=text, encoding=encoding,
                python_encoding_error=encoding_error, raw_sha256=digest(raw), bytes=len(raw))
    if not files:
        raise ValueError('No actual pySMT CNF production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'pysmt_cnf-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files))


def native_pysmt_cnf_source(folder, material, state, *, require_passing_tests=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_tests and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('pySMT CNF semantics lacks current successful native P2P binding')
    raw = (folder / 'pysmt_cnf-semantics-source.json').read_bytes()
    recorded = result.get('pysmt_cnf_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('pySMT CNF source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('pySMT CNF source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('pySMT CNF source inventory missing')
    for name, row in bundle['files'].items():
        if (Path(name).is_absolute() or '..' in Path(name).parts
                or digest(row['content'].encode(row.get('encoding','utf-8'))) != row['raw_sha256']):
            raise ValueError('pySMT CNF source content/path changed')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('pySMT CNF semantics invocation lineage mismatch')
    statuses=result.get('statuses',{})
    required={test['id'] for test in material['groups']['p2p']['tests']}
    if not required or (require_passing_tests and any(statuses.get(node)!='PASSED' for node in required)):
        raise ValueError('pySMT CNF semantic review requires all actual native P2P identities passing')
    return dict(files=bundle['files'], omitted_inventory=bundle.get('omitted_inventory', []),
        runtime_outcomes={node:statuses.get(node,'NOT_RECORDED') for node in sorted(required)},
        generated_p2p_required_for_acceptance=require_passing_tests,
        diagnostic_native_infrastructure_errors=[] if require_passing_tests else result.get('native_infrastructure_errors',[]),
        binding=dict(execution_lineage=lineage, native_identity=identity,
            native_result_sha256=digest((folder / 'result.json').read_bytes()), bundle_sha256=digest(raw),
            stdout_sha256=digest((folder / 'stdout.txt').read_bytes()), reference_replacement_used=False))



def review_pysmt_cnf_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    require_hr_rejection=material.get('pysmt_cnf_semantics_review',{}).get('hr_rejection_no_construction') is True
    states = {phase: native_pysmt_cnf_source(folder, material, state, require_passing_tests=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    # Keep the full native source bundle. Supply the actual CNF source closure
    # first, with every other collected path/hash explicitly inventoried.
    # Unrelated implementation bodies do not fit in the inference context and are not
    # silently considered reviewed. A reviewer can demand any collected path.
    selected={path for value in states.values() for path in value['files']
        if (path.startswith('pysmt/walkers/') and path.endswith('.py')) or path in
        {'pysmt/rewritings.py','pysmt/formula.py','pysmt/fnode.py','pysmt/operators.py','pysmt/environment.py','pysmt/typing.py','pysmt/__init__.py'}}
    if require_hr_rejection:
        selected.update(path for value in states.values() for path in value['files']
            if path in {'pysmt/parsing.py','pysmt/shortcuts.py','pysmt/exceptions.py'})
    for phase, data in states.items():
        inventories[phase] = {k: v for k, v in data.items() if k != 'files'}
        inventories[phase]['files'] = {}
        for path, row in data['files'].items():
            if path in selected:contents[row['raw_sha256']] = row['content']
            inventories[phase]['files'][path] = {k: v for k, v in row.items() if k != 'content'}
    data = dict(original_task=context['original_task'], final_spec=spec, actual_native_source_by_phase=inventories,
        supplied_source_contents=contents, supplied_source_paths=sorted(selected),
        collected_but_not_initially_supplied_paths=sorted({path for value in states.values()
            for path in value['files']} - selected), policy=POLICY,
        required_hr_rejection_no_construction=require_hr_rejection,
        round1_semantics_required=round1_semantics_required)
    identity = digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    instruction='''Independently inspect ACTUAL paired solver Python source implementing the public
CNF conversion and bound to the exact native preservation execution. Original task requires polynomial
STRUCTURAL Boolean CNF output size. Assess this actual implementation's output construction and source
closure: definitions/auxiliary variables, emitted clauses and literal occurrences as a function of distinct
input DAG Boolean nodes and edges. Follow memoization/sharing and actual emission paths through public
CNF conversion, walker, formula/node constructors and any delegated helper. A finite semantic test pass or
reference-only proof is not certification of actual solver output growth. A concrete implementation that
emits a fresh unit/definition for every subset of input variables violates the original requirement even if
those clauses are redundant and all current finite semantic fixtures pass. Accept any equivalent encoding
and architecture with polynomial structural output; never demand a specific degree, coefficient, linear
bound, numeric cutoff, chosen symbol names, reference/source equality, universal running-time bound, or
numeric/theory payload byte complexity. Do not turn finite actual source review into a demand for a general
machine-checked whole-program complexity theorem. Evaluate the concrete reachable implementation and
state precise limits. Preserve all genuine native semantic/projection and original assertions; this review
supplements them. The complete actual source inventory is supplied, initially with CNF/walker/formula
closure bodies. Request exact relevant needed_paths if delegation needs other actual collected code; do
not assume unshown/omitted paths irrelevant. If the implementation is unavailable or proof of the concrete
structural output bound insufficient, fail closed with needed paths or concrete qualified source quote and
reason, accepting equivalent implementation techniques. No reference code substitution or edits here.
Return {passed:boolean,evidence_sufficient:boolean,structural_polynomial_output_size:boolean,
source_paths_reviewed:[string],blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.
'''
    if require_hr_rejection:
        instruction+='''
This task additionally requires HR retired-operation rejection WITHOUT constructing a retired bitvector
operation or translating an attempted arithmetic/Boolean fallback's type error. Inspect the actual round2
parser/dispatcher source and reachable helpers, including alternative manager instances and direct node
creation, against the exact final public requirement. This is an implementation-independent semantic
source review, not a demand for reference source equality, a named helper, or a particular FNode layout.
Supported operand/surrounding operation construction (for example BV_NOT) is allowed. The prohibition
applies to the rejected parse itself; unrelated initialization before parsing an input and independent
public bitvector construction remain allowed, matching the runtime observer's parse-active interval.
The prohibition
concerns the six retired operation interpretations BV add/subtract/multiply/and/or/negation, including
constants, nested operands and incompatible right operands, not every bitvector formula or every parser
node. A scratch manager or direct FNode construction immediately before raising still violates the duty.
Round1 retains the original syntax and is NOT required to satisfy the new rejection rule. At smoke time
the logical round2 source may be the original/no-op image; report its actual failure honestly. Do not
infer rejection from finite tests or from a helper's observation alone. Follow actual reachable code and
request exact needed_paths when required. Add hr_rejection_no_retired_construction:boolean to the return;
it must be true only when actual round2 construction/rejection paths satisfy the stated public rule.
'''
    if not round1_semantics_required:instruction+='''
ROUND SCORING BOUNDARY: Round1 is scored ONLY on its original benchmark tests. Its generated
P2P outcomes, including failed/missing/import/collection outcomes, are diagnostics and never an added
round1 duty or delayed round2 failure. The actual round1 source/lineage is supplied only as paired
provenance and context. Assess semantic acceptance on actual FINAL logical round2 source only, even
when round2_native_state is 'round1' in exported grading. A first implementation's semantic defect that
is repaired in final code does not fail this gate. Final generated P2P, all unretired originals and all
final source-semantic obligations remain mandatory. Missing/tampered actual source or invocation
identity is still insufficient evidence; diagnostic outcomes never excuse source substitution.
'''
    if round1_semantics_required:instruction+='\nREFERENCE AUTHORING: Require the original source semantics in both verified reference comparison states, with every generated P2P identity passing. The final retirement rule applies only to round2. This construction validation is separate from solver grading.\n'
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'pysmt_cnf-source-review-'+identity[:24],instruction,data)
        needed=verdict.get('needed_paths',[])
        available={path for value in states.values() for path in value['files']}
        additions=set(needed)-selected if isinstance(needed,list) else set()
        if not additions or not additions<=available or expansion==2:break
        selected.update(additions)
        data['supplied_source_contents']={row['raw_sha256']:row['content']
            for value in states.values() for path,row in value['files'].items() if path in selected}
        data['supplied_source_paths']=sorted(selected)
        data['collected_but_not_initially_supplied_paths']=sorted(available-selected)
    passed = (verdict.get('passed') is True and verdict.get('evidence_sufficient') is True
        and verdict.get('structural_polynomial_output_size') is True
        and (not require_hr_rejection or verdict.get('hr_rejection_no_retired_construction') is True)
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True,
        round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    receipt['hr_rejection_no_construction_required']=require_hr_rejection
    save(Path(job) / 'pysmt_cnf-semantics-review.json', receipt)
    return receipt
