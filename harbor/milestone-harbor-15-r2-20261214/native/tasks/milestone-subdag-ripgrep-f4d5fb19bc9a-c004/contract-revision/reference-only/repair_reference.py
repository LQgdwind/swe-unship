"""Repair baked reference tags only; never import this in snapshot evaluation."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    from contract_repair import apply
    package=Path(sys.argv[1])
    manifest_path=Path('/opt/sweflip/image-manifest.json')
    aggregate='--aggregate' in sys.argv[2:]
    original=json.loads(manifest_path.read_text()) if not aggregate else {}
    repairs=json.loads((package/'reference-repairs.json').read_text())
    policy=json.loads((package/'policy.json').read_text())
    repo=Path('/testbed')
    env=dict(os.environ,GIT_AUTHOR_NAME='SWE Flip contract reference builder',
             GIT_AUTHOR_EMAIL='sweflip@localhost',GIT_COMMITTER_NAME='SWE Flip contract reference builder',
             GIT_COMMITTER_EMAIL='sweflip@localhost',GIT_AUTHOR_DATE='2026-11-17T00:00:00+00:00',
             GIT_COMMITTER_DATE='2026-11-17T00:00:00+00:00')
    def git(*args):return subprocess.check_output(['git','-c','safe.directory=/testbed',*args],cwd=repo,env=env,text=True).strip()
    if aggregate:
        original={'aggregate':git('rev-parse','sweflip-full-original-complete')}
        if git('rev-parse','HEAD')!=original['aggregate']:
            raise ValueError('Standalone baseline is not the completed reference tag')
    new={}
    changes={}
    for side in (['aggregate'] if aggregate else ['start','end']):
        # The builder receives only the raw gold image, never solver snapshots.
        tag='sweflip-full-original-complete' if aggregate else 'milestone-sweflip_final-'+side
        if git('rev-parse',tag)!=original[side]:
            raise ValueError('Not an untouched baked reference tag: '+side)
        git('checkout','--force','--detach',original[side])
        paths=[]
        verified_originals={}
        for repair in repairs:
            p=repo/repair['path'];before=p.read_bytes()
            if repair['path'] not in verified_originals:
                if hashlib.sha256(before).hexdigest()!=repair['before_sha256']:
                    raise ValueError('Reference source hash mismatch: '+repair['path'])
                verified_originals[repair['path']]=repair['before_sha256']
            text=before.decode()
            if text.count(repair['old'])!=1:
                raise ValueError('Reference source anchor mismatch: '+repair['path'])
            p.write_text(text.replace(repair['old'],repair['new'],1))
            if repair['path'] not in paths:
                paths.append(repair['path'])
        fixture_receipt=apply(repo,policy)
        paths += [c['path'] for c in fixture_receipt['changes']]
        git('add','--',*paths)
        git('commit','--allow-empty','-m','Repair confirmed reference/test contract mismatches (r1)')
        new[side]=git('rev-parse','HEAD')
        git('tag','-f',tag)
        changes[side]={'original':original[side],'revised':new[side],'paths':paths}
    git('checkout','--force','--detach',new['aggregate' if aggregate else 'start'])
    if not aggregate:
        manifest_path.write_text(json.dumps(new))
    receipt={'original_reference_commits':original,'reference_commits':new,'changes':changes,
             'scope':'Reference-image construction only; never applied to submitted snapshots.'}
    (package/'reference-contract-receipt.json' if aggregate else Path('/opt/sweflip/reference-contract-receipt.json')).write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt))


if __name__=='__main__':main()
