"""Use the official release's identity rules, retaining every raw observation."""
import ast
from pathlib import Path


def source(harness):
    evaluator = (Path(harness) / 'e2e/evaluator.py').read_text(encoding='utf-8')
    tree = ast.parse(evaluator)
    functions = '\n\n'.join(ast.get_source_segment(evaluator, n) for n in tree.body
                            if isinstance(n, ast.FunctionDef) and n.name in {'normalize_java_hashcode', 'normalize_ginkgo_nodeid'})
    normalizer = (Path(harness) / 'utils/test_id_normalizer.py').read_text(encoding='utf-8')
    # Keep upstream code verbatim; only the dispatch/aggregation below is local.
    return ('from __future__ import annotations\nimport re\n' + functions + '\n' + normalizer + '''
def canonical(node, framework):
    if framework in ('maven', 'gradle'): return normalize_java_hashcode(node)
    if framework == 'ginkgo': return normalize_ginkgo_nodeid(node)
    if framework == 'go_test': return TestIdNormalizer('go_test').normalize(node)
    return node
''')


def canonicalizer(harness):
    namespace = {}
    exec(compile(source(harness), '<official-milestone-identities>', 'exec'), namespace)
    return namespace['canonical']
