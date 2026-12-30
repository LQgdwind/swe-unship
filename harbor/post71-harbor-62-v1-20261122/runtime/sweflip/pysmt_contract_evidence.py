"""Source-bound evidence for the post-71 pySMT contract correction.

This is construction evidence, never an equality requirement on solver code.
The independent reviewer decides whether the implementation supports the claim.
"""
import ast
import hashlib
import json
from pathlib import Path


def _sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def complexity_evidence(supplement):
    files=supplement['source_files']
    required=['pysmt/rewritings.py','pysmt/walkers/dag.py','pysmt/formula.py',
        'pysmt/fnode.py','pysmt/simplifier.py','pysmt/type_checker.py',
        'pysmt/walkers/generic.py','pysmt/walkers/tree.py','pysmt/environment.py']
    missing=[name for name in required if name not in files]
    if missing:raise ValueError('Missing actual CNF dependencies: '+str(missing))
    for name in required:
        expected=supplement.get('source_sha256',{}).get(name)
        if not expected or expected!=_sha(files[name]):
            raise ValueError('Source evidence digest mismatch: '+name)
    tree=ast.parse(files['pysmt/rewritings.py'])
    classes=[node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='CNFizer']
    if len(classes)!=1:raise ValueError('Expected one actual CNFizer class')
    node=classes[0];lines=files['pysmt/rewritings.py'].splitlines()
    candidate_analysis=[
        'Let V be the number of distinct input DAG nodes and E the number of argument edges; include referenced atom data and preexisting environment symbol names in the input size.',
        'DagWalker computes a handler result only when the node is absent from memoization. Its stack may revisit pending nodes; inspect those revisits rather than incorrectly claiming every stack entry is unique. Once computed, all descendants are memoized and later duplicate expansions add no descendants. Repeated adjacency scans remain polynomial.',
        'CNFizer._key_var allocates at most one fresh Boolean key per encountered nontrivial Boolean formula. Boolean symbols/constants and theory atoms do not enumerate truth assignments.',
        'Each And/Or node of arity d adds at most d+1 local clauses with O(d) literals. Not adds two binary clauses; Implies adds three clauses; Iff and Boolean Ite add four clauses each. Descendant CNFs are unioned as frozensets, not multiplied by distribution.',
        'The clauses at any node are a subset of local clauses introduced at reachable descendants. Summing unique local clauses yields O(V+E) final clause/literal occurrences, plus the top unit. Cached per-node descendant sets and repeated unions/copies can cost more than linear time or storage, but remain polynomial in V+E; inspect precise helper costs and do not assert universal encoding constants.',
        'convert only scans/simplifies literal clauses; convert_as_formula builds one Or per clause and an And over these. Formula-manager hash-consing retains DAG sharing. Inspect Not(...).simplify and fresh-name collision handling; do not silently assume arbitrary theory simplification or debug/custom environments have constant cost.',
        'Propositional default-environment complexity must be distinguished from arbitrary user-installed walkers, custom environments, bit-complexity of large theory constants, unsupported quantifiers, and serialization that explicitly expands DAGs to trees.',
        'This source review is reference-construction evidence only. It neither proves arbitrary solver implementations polynomial from finite runtime probes nor permits requiring a solver to match this source/layout/encoding.'
    ]
    return dict(task_id=supplement['task_id'],reference_image_id=supplement['reference_image_id'],
        source_sha256={name:_sha(files[name]) for name in files},
        source_files=files,cnf_class=dict(path='pysmt/rewritings.py',first_line=node.lineno,
            last_line=node.end_lineno,content='\n'.join(lines[node.lineno-1:node.end_lineno])),
        candidate_analysis=candidate_analysis,
        obligation='Original noncanonical polynomial-size Tseitin CNF with projected equisatisfiability; no fixed size<500 cutoff or particular canonical encoding.')


def review_complexity(folder,supplement):
    from .requirements_audit import model_call
    from .bulk_review import save
    evidence=complexity_evidence(supplement)
    identity=_sha(json.dumps(evidence,sort_keys=True,ensure_ascii=False))
    verdict=model_call(Path(folder),'pysmt-cnf-complexity-source-review-v1-'+identity[:20],'''Independently
review the actual supplied CNF implementation and all supplied reachable helper bodies. The candidate_analysis
is a hypothesis, not authority. Determine whether the ORIGINAL polynomial-size/construction requirement is
supported on its originally supported domain. Inspect DAG traversal, repeated pending-node expansions,
memoization, recursion, fresh-symbol collisions, clause-set copying/unions, literal simplification, formula
rebuilding and source/data size. Give explicit V/E size accounting and a polynomial upper bound if justified.
Identify any unsupported domain assumptions or missing reachable source; reject or limit the claim instead
of inventing evidence. Do not demand an exact encoding, fresh name, universal numerical cutoff, solver source
layout or equality to reference bytes. Distinguish quantifier-free propositional conversion, theory-atom cost,
custom/debug environments and tree serialization. Do not claim finite execution samples prove asymptotics.
This is independent source analysis of the fixed reference; not native execution, candidate acceptance, or
evidence that arbitrary solver implementations meet the same complexity. No changes allowed.
Return {passed:boolean,domain:string,proof:[{claim,source_paths,source_quotes,reason}],
output_size_bound:string,construction_time_bound:string,auxiliary_variable_bound:string,
blockers:[string],limits:[string],solver_evaluation_implications:[string]}.''',evidence)
    receipt=dict(evidence_sha256=identity,task_id=supplement['task_id'],
        reference_image_id=supplement['reference_image_id'],source_sha256=evidence['source_sha256'],
        independent_model='gpt-6.1-sol',verdict=verdict,
        reference_construction_only=True,does_not_impose_solver_source_equality=True)
    save(Path(folder)/'cnf-complexity-source-review-v1.json',receipt)
    return receipt


def serializer_assertion_proposal(material):
    """Return an unapplied exact proposal; caller must run normal three-round gates."""
    path='tests/test_sweflip_preservation.py'
    text=material['test_files'][path]
    replacements=[
        ("    if isinstance(text, bytes):\n        text = text.decode('utf-8')\n",
         "    assert isinstance(text, str), 'serialize must return its public string result'\n"),
        ("        return text.decode('utf-8') if isinstance(text, bytes) else text\n",
         "        assert isinstance(text, str), 'serialize must return its public string result'\n        return text\n")]
    for old,new in replacements:
        if text.count(old)!=1:raise ValueError('Serializer proposal anchor is not unique')
        text=text.replace(old,new,1)
    ast.parse(text)
    return dict(path=path,old_sha256=_sha(material['test_files'][path]),new_sha256=_sha(text),
        replacements=[dict(old=old,new=new) for old,new in replacements],proposed_test_body=text,
        genuine_requirement='The original serialize API returns a string; bytes normalization must not mask violation.',
        applied=False,requires_fresh_native_validation=True)


def reviewed_source_supplement(folder,receipt):
    """Supply exact reviewed source, never infer approval from a matching digest."""
    expected=receipt.get('source_sha256',{})
    if not expected:return None
    for path in sorted((Path(folder)/'completed-source-supplements').glob('*.json')):
        supplement=json.loads(path.read_text(encoding='utf-8'))
        if supplement.get('reference_image_id')!=receipt.get('reference_image_id'):continue
        files=supplement.get('source_files',{})
        if set(files)!=set(expected):continue
        if any(_sha(text)!=expected[name] for name,text in files.items()):continue
        return dict(source_artifact=str(path),reference_image_id=supplement['reference_image_id'],
            source_sha256=expected,source_files=files,source_matches_review_receipt=True,
            independent_acceptance_granted=False)
    return None


def reference_identical_reviewed_source(supplement,context):
    """Avoid duplicate full bodies only when the supplied primary source matches."""
    files=supplement.get('source_files',{})
    expected=supplement.get('source_sha256',{})
    primary=context.get('source_files',{})
    if not files or set(files)!=set(expected):return supplement
    for name,body in files.items():
        value=primary.get(name)
        if isinstance(value,dict):
            if value.get('complete') is False:return supplement
            value=value.get('content')
        if (not isinstance(value,str) or _sha(body)!=expected[name]
                or _sha(value)!=expected[name]):return supplement
    result={key:value for key,value in supplement.items() if key!='source_files'}
    result['source_files_reference']=dict(context_path='source.source_files',
        file_paths=sorted(files),source_sha256=expected,
        all_referenced_bodies_present_and_identical=True,
        interpretation='Each named full source body is already present at this context path; dict entries contain it in content. No reviewed source is omitted from the complete context.')
    return result
