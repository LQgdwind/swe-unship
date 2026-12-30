"""Copied as the explicit launcher's sitecustomize.py; never installed globally."""
import os
if os.environ.get('SWEFLIP_CONTRACT_REVISION_TASK'):
    try:
        import hashlib
        import json
        from pathlib import Path
        import sys
        task=Path(os.environ['SWEFLIP_CONTRACT_REVISION_TASK']).resolve()
        harness=Path(os.environ['SWEFLIP_CONTRACT_REVISION_HARNESS']).resolve()
        audit=Path(os.environ['SWEFLIP_CONTRACT_REVISION_AUDIT'])/str(os.getpid())
        manifest=json.loads((task/'contract-revision/manifest.json').read_text())
        for name,digest in manifest['runtime_files'].items():
            if hashlib.sha256((task/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('Revision runtime digest mismatch: '+name)
        sys.path[:0]=[str(task/'tools'),str(harness),str(harness/'harness')]
        from harness.e2e import evaluator
        import full_milestone_final_runtime_supplement
        import contract_revision_runtime
        full_milestone_final_runtime_supplement.install(evaluator,audit/'launch')
        contract_revision_runtime.install(evaluator,task,audit/'fixtures')
    except Exception:
        import traceback
        traceback.print_exc()
        # Python normally ignores sitecustomize errors. A revision must fail
        # closed instead of silently falling back to the original tests.
        os._exit(78)
