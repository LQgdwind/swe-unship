"""Explicit adapter for running the pinned harness with revised fixtures.

The upstream checkout is unmodified. The launcher installs this adapter before
running the requested harness entry point. Every container adaptation is saved.
"""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


def install(evaluator, task, audit, *, allow_original_config=False):
    task, audit = Path(task).resolve(), Path(audit).resolve()
    audit.mkdir(parents=True, exist_ok=True)
    policy_path = task/'contract-revision/policy.json'
    module_path = task/'contract-revision/contract_repair.py'
    manifest = json.loads((task/'contract-revision/manifest.json').read_text())
    manifest_sha=hashlib.sha256((task/'contract-revision/manifest.json').read_bytes()).hexdigest()
    for name in manifest['files']:
        if hashlib.sha256((task/'contract-revision'/name).read_bytes()).hexdigest() != manifest['files'][name]:
            raise ValueError('Revision file digest mismatch: '+name)
    policy = json.loads(policy_path.read_text())
    if getattr(evaluator.PatchEvaluator, '_sweflip_contract_revision', None):
        raise ValueError('Contract revision already installed')
    original_init = evaluator.PatchEvaluator.__init__
    material = json.loads((task/'tests/payload/material.json').read_text()) if (task/'tests/payload/material.json').exists() else {}
    def initialize(self,*args,**kwargs):
        original_init(self,*args,**kwargs)
        if self.repo_name!=policy['workspace']:
            raise ValueError('Contract revision belongs to a different workspace')
        if not allow_original_config and self.repo_config.get('sweflip_contract_revision')!={
                'version':manifest['version'],'manifest_sha256':manifest_sha}:
            raise ValueError('Repository config does not bind this contract revision manifest')
        fixtures=set(material.get('test_files',{})) if self.milestone_id=='sweflip_final' else set()
        if policy['repo']=='navidrome' and self.milestone_id in policy.get('evaluation_stages',['sweflip_final']):
            fixtures.add('core/mock_library_service.go')
        self.prune_keep_list=sorted(set(self.prune_keep_list)|fixtures)
    evaluator.PatchEvaluator.__init__ = initialize

    def adapt(instance, phase):
        if instance.milestone_id not in policy.get('evaluation_stages',['sweflip_final']):
            return True,''
        # Config bindings and original snapshot integrity remain enforced by
        # the pinned evaluator. Corrections touch trusted fixtures only.
        if instance.milestone_id == 'sweflip_final':
            for name in ['worker.py','milestone_adapter.py','contract_repair.py','contract-policy.json','request.json']:
                src = task/'contract-revision/native'/name
                if src.is_file():
                    subprocess.run(['docker','cp',str(src),
                                    instance.container_name+':/opt/sweflip/'+name],check=True,capture_output=True)
        has_python = subprocess.run(['docker','exec',instance.container_name,'sh','-c','command -v python3 >/dev/null 2>&1'],
                                    capture_output=True).returncode == 0
        if has_python:
            for source, destination in [(module_path,'/tmp/sweflip-contract-repair.py'),
                                        (policy_path,'/tmp/sweflip-contract-policy.json')]:
                subprocess.run(['docker','cp',str(source),instance.container_name+':'+destination],check=True,capture_output=True)
            result = subprocess.run(['docker','exec',instance.container_name,'python3',
                '/tmp/sweflip-contract-repair.py','/testbed','/tmp/sweflip-contract-policy.json',instance.milestone_id],
                capture_output=True,text=True)
            rc, stdout, stderr = result.returncode, result.stdout, result.stderr
        else:
            import importlib.util, tempfile
            spec = importlib.util.spec_from_file_location('sweflip_contract_repair_host', str(module_path))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            changes = []
            with tempfile.TemporaryDirectory(prefix='sweflip-repair-') as tmp:
                tmp_path = Path(tmp)
                for rel in policy.get('paths', []):
                    local_file = tmp_path / rel
                    local_file.parent.mkdir(parents=True, exist_ok=True)
                    cp_out = subprocess.run(['docker','cp',instance.container_name+':/testbed/'+rel,str(local_file)],
                                            capture_output=True,text=True)
                    if cp_out.returncode != 0 or not local_file.is_file():
                        continue
                    before = local_file.read_text(encoding='utf-8', errors='surrogateescape')
                    after = mod.repair_text(policy['repo'], rel, before, policy)
                    if after != before:
                        local_file.write_text(after, encoding='utf-8', errors='surrogateescape')
                        subprocess.run(['docker','cp',str(local_file),instance.container_name+':/testbed/'+rel],
                                       check=True,capture_output=True)
                        changes.append({'path': rel,
                                        'before_sha256': hashlib.sha256(before.encode('utf-8', errors='surrogateescape')).hexdigest(),
                                        'after_sha256': hashlib.sha256(after.encode('utf-8', errors='surrogateescape')).hexdigest()})
            rc = 0
            stdout = json.dumps({'version': mod.VERSION, 'milestone': instance.milestone_id,
                                 'changes': changes, 'submitted_production_implementation_rewritten': False,
                                 'transport': 'host-docker-cp'}) + '\n'
            stderr = ''
        receipt = {'phase':phase,'milestone':instance.milestone_id,'policy_sha256':manifest['files']['policy.json'],
                   'adapter_sha256':manifest['files']['contract_repair.py'],'exit':rc,
                   'stdout':stdout,'stderr':stderr}
        directory = audit/instance.milestone_id
        directory.mkdir(parents=True,exist_ok=True)
        index = len(list(directory.glob(phase+'-*.json')))
        (directory/(phase+'-'+str(index)+'.json')).write_text(json.dumps(receipt,indent=2))
        if rc:
            return False,'Versioned fixture repair failed: '+(stderr or stdout)[-3000:]
        return True,''

    closure = evaluator.PatchEvaluator._run_post_snapshot_script
    def before_compile(self, base_suffix='end'):
        ok, error = closure(self,base_suffix)
        if not ok:
            return ok,error
        # Go's module closure compiles production packages next, so fixtures
        # compiled as ordinary Go files must already be self contained.
        if policy['repo'] in ['navidrome','go-zero']:
            return adapt(self,'before-module-closure')
        return True,''
    evaluator.PatchEvaluator._run_post_snapshot_script = before_compile
    apply_tar = evaluator.PatchEvaluator._apply_tar_to_container
    def after_graft(self,base_suffix='end',gt_test_suffix=None):
        ok,error=apply_tar(self,base_suffix,gt_test_suffix)
        if not ok:
            return ok,error
        # Rust authoritative test grafting runs after the official hook. Apply
        # test corrections here, so grafting cannot restore defective probes.
        return adapt(self,'after-test-graft')
    evaluator.PatchEvaluator._apply_tar_to_container = after_graft
    evaluator.PatchEvaluator._sweflip_contract_revision = manifest['version']


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--harness',type=Path,required=True)
    parser.add_argument('--task',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--audit',type=Path)
    parser.add_argument('--check-runtime',action='store_true',help='Check parent and child adapter startup; do not start a solver')
    parser.add_argument('entry',nargs='?',default='scripts/run_all.py',help='Harness entry point relative to --harness')
    parser.add_argument('args',nargs='*')
    args,extra=parser.parse_known_args()
    harness=args.harness.resolve()
    expected=json.loads((args.task/'sequence-provenance.json').read_text())['harness_commit']
    actual=subprocess.check_output(['git','-C',str(harness),'rev-parse','HEAD'],text=True).strip()
    if actual!=expected:
        raise ValueError('Harness HEAD differs from pinned provenance')
    entry=(harness/args.entry).resolve()
    if not entry.is_relative_to(harness):
        raise ValueError('Entry point escapes harness')
    # run_all starts detached Python workers. The dedicated startup directory
    # propagates this explicit adapter to those children as well.
    env=dict(os.environ,SWEFLIP_CONTRACT_REVISION_TASK=str(args.task.resolve()),
             SWEFLIP_CONTRACT_REVISION_HARNESS=str(harness),
             SWEFLIP_CONTRACT_REVISION_AUDIT=str((args.audit or args.task/'contract-revision-audit').resolve()))
    env['PYTHONPATH']=os.pathsep.join([str(args.task/'tools/revision-bootstrap'),str(harness),str(harness/'harness'),env.get('PYTHONPATH','')])
    if args.check_runtime:
        child="from harness.e2e.evaluator import PatchEvaluator; import json; v=PatchEvaluator._sweflip_contract_revision; print(json.dumps({'child_revision':v}))"
        check="from harness.e2e.evaluator import PatchEvaluator; import subprocess,sys,json; print(json.dumps({'parent_revision':PatchEvaluator._sweflip_contract_revision})); subprocess.run([sys.executable,'-c',"+repr(child)+"],check=True)"
        sys.exit(subprocess.run([sys.executable,'-c',check],cwd=harness,env=env).returncode)
    if args.entry not in ['scripts/run_all.py','harness/e2e/run_e2e.py']:
        raise ValueError('Supported revised entry points: scripts/run_all.py and harness/e2e/run_e2e.py')
    sys.exit(subprocess.run([sys.executable,str(entry),*args.args,*extra],cwd=harness,env=env).returncode)


if __name__=='__main__':
    main()
