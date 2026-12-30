"""Run generated browser-only probes against the live, isolated product."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from worker import capture_statuses


def main():
    material = json.loads(Path('/payload/material.json').read_text())
    group = sys.argv[1]
    root = Path('/probes')
    root.mkdir(exist_ok=True)
    hashes = {}
    for name, body in material['test_files'].items():
        p = root / name
        if Path(name).is_absolute() or '..' in Path(name).parts or not p.name.startswith('test_sweflip_'):
            raise ValueError('Invalid browser probe path')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
        hashes[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    os.chdir(root)
    env = dict(os.environ, PYTHONPATH='/payload/probe-libs:/payload', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',
               PYTEST_ADDOPTS='-p capture_plugin', SWEFLIP_CAPTURE='/results/capture.json')
    selectors = material['groups'][group]['selectors']
    start = time.time()
    with open('/results/stdout.txt', 'w') as out, open('/results/stderr.txt', 'w') as err:
        run = subprocess.run([sys.executable, '-m', 'pytest', '-c', '/payload/pytest.ini',
                              '--rootdir=/probes', '-v', '-rA', *selectors], env=env,
                             stdout=out, stderr=err, timeout=900)
    p = Path('/results/capture.json')
    cap = json.loads(p.read_text()) if p.exists() else {}
    statuses = capture_statuses(cap)
    errors = []
    if cap.get('exitstatus') not in {0, 1} or any(v in {'ERROR', 'MISSING'} for v in statuses.values()):
        errors.append('Browser probe collection/setup/teardown failed')
    if any(any(marker in (e.get('longrepr') or '') for marker in
               ['TimeoutError:', 'net::ERR_', 'TargetClosedError:', 'ConnectionRefusedError:'])
           for e in cap.get('events', [])):
        errors.append('Browser/tool/loading timeout is not a behavioral transition')
    Path('/results/result.json').write_text(json.dumps(dict(ok=True, statuses=statuses,
        semantic_assertions=[json.loads(p.read_text()) for p in sorted(Path('/results/semantic-assertions').glob('*.json'))],
        test_sha256=hashes, selectors=selectors, native_returncode=run.returncode,
        native_infrastructure_errors=errors, elapsed_seconds=time.time() - start), indent=2))


if __name__ == '__main__':
    main()
