"""Prepare a derived sequence for the pinned, unmodified SWE-Milestone harness.

Copied into each exported multi-stage task. No model credentials are required.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys


def run(*argv, **kwargs):
    return subprocess.check_output(argv, text=True, **kwargs).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--harness', type=Path, required=True, help='Pinned SWE-Milestone source checkout')
    parser.add_argument('--relay', action='store_true', help='Use the bundled registry relay through the CPU cluster proxy')
    parser.add_argument('--metadata-only', action='store_true', help='Prepare/check data and configuration without pulling/building images')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    sequence = json.loads((root / 'sequence.json').read_text(encoding='utf-8'))
    baked = json.loads((root / 'milestone-overlay-image.json').read_text(encoding='utf-8'))
    data = root / 'milestone-data'
    version = baked['version']
    workspace = data / sequence['workspace']
    harness = args.harness.resolve()
    expected = json.loads((root / 'sequence-provenance.json').read_text(encoding='utf-8'))['harness_commit']
    if run('git', '-C', str(harness), 'rev-parse', 'HEAD') != expected:
        raise RuntimeError('Harness commit does not match the frozen source provenance')
    if not (data / '.git').exists():
        run('git', 'init', str(data))
        run('git', '-C', str(data), 'config', 'user.name', 'SWE Flip data builder')
        run('git', '-C', str(data), 'config', 'user.email', 'sweflip@localhost')
        run('git', '-C', str(data), 'add', '.')
        env = dict(os.environ, GIT_AUTHOR_DATE='2026-11-13T00:00:00+00:00', GIT_COMMITTER_DATE='2026-11-13T00:00:00+00:00')
        run('git', '-C', str(data), 'commit', '-m', 'Frozen derived SWE Flip milestone data', env=env)
        run('git', '-C', str(data), 'tag', version)
    if run('git', '-C', str(data), 'status', '--porcelain'):
        raise RuntimeError('Derived data has uncommitted changes; preserve and review them before preparing again')
    if run('git', '-C', str(data), 'rev-parse', 'HEAD') != run('git', '-C', str(data), 'rev-parse', 'refs/tags/' + version):
        raise RuntimeError('Derived data does not match its pinned release tag')
    if not args.metadata_only:
        aliases = json.loads((root / 'inherited-image-pins.json').read_text(encoding='utf-8'))
        for index, (alias, pin) in enumerate(aliases.items()):
            existing = subprocess.run(['docker', 'image', 'inspect', pin], capture_output=True, text=True)
            image = pin
            if existing.returncode:
                if args.relay:
                    output = root / ('pull-inherited-' + str(index) + '.json')
                    subprocess.run([sys.executable, str(root / 'tools/image_pull_proxy.py'), pin, str(output)], check=True)
                    image = json.loads(output.read_text(encoding='utf-8'))['image_id']
                else:
                    subprocess.run(['docker', 'pull', pin], check=True)
            subprocess.run(['docker', 'tag', image, alias], check=True)
        build_cmd = ['docker', 'build', '--cpu-period', '100000', '--cpu-quota', '1600000', '--memory', '96g']
        build_proxy = (os.environ.get('SWEFLIP_BOOTSTRAP_PROXY')
                       or os.environ.get('https_proxy') or os.environ.get('HTTPS_PROXY')
                       or os.environ.get('http_proxy') or os.environ.get('HTTP_PROXY') or '')
        if build_proxy:
            build_cmd += ['--build-arg', 'HTTP_PROXY=' + build_proxy, '--build-arg', 'HTTPS_PROXY=' + build_proxy]
        build_cmd += ['-t', baked['image'], str(workspace / 'dockerfiles' / sequence['final_stage'])]
        subprocess.run(build_cmd, env=dict(os.environ, DOCKER_BUILDKIT='0'), check=True)
        actual = json.loads(run('docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'cat',
                                baked['image'], '/opt/sweflip/image-manifest.json'))
        if actual != baked['reference_commits']:
            raise RuntimeError('Rebuilt final image has different reference commits')
    environment = dict(SWE_MILESTONE_DATA_ROOT=str(data.resolve()), SWE_MILESTONE_IMAGE_TAG=version)
    (root / 'sequence-env.json').write_text(json.dumps(environment, indent=2), encoding='utf-8')
    env_text = '\n'.join('export ' + key + '=' + shlex.quote(value) for key, value in environment.items()) + '\n'
    (root / 'sequence-env.sh').write_text(env_text, encoding='utf-8')
    verify = "from pathlib import Path; from harness.e2e.data_version import inspect_data_version; import json; r=inspect_data_version(Path(__import__('os').environ['SWE_MILESTONE_DATA_ROOT'])); print(json.dumps(r)); assert r['state']=='match'"
    subprocess.run([sys.executable, '-c', verify], cwd=harness, env=dict(os.environ, **environment), check=True)
    # Leave model/endpoint credentials to the solver's own trial configuration.
    config = ('data_root: ' + json.dumps(str(data.resolve())) + '\ntrial_name: sweflip_' + version.replace('.', '_')
              + '\nagent: codex\nmodel: gpt-6.1-sol\nreasoning_effort: high\ntimeout: 18000\n')
    (root / 'sequence-trial.yaml').write_text(config, encoding='utf-8')
    print('Prepared data version ' + version + ('; images not built (--metadata-only).' if args.metadata_only else '.'))
    print('source ' + shlex.quote(str(root / 'sequence-env.sh')))
    if (root / 'contract-revision/manifest.json').exists():
        print('python ' + shlex.quote(str(root / 'tools/contract_revision_runtime.py'))
              + ' --harness ' + shlex.quote(str(harness)) + ' --task ' + shlex.quote(str(root))
              + ' scripts/run_all.py --config ' + shlex.quote(str(root / 'sequence-trial.yaml')))
    else:
        print('python ' + shlex.quote(str(harness / 'scripts/run_all.py')) + ' --config ' + shlex.quote(str(root / 'sequence-trial.yaml')))


if __name__ == '__main__':
    main()
