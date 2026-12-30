"""Config-only evaluator launch correction for the baked final images."""
import hashlib,json,subprocess,tarfile
from pathlib import Path

def install(evaluator,audit_dir):
    audit=Path(audit_dir);audit.mkdir(parents=True,exist_ok=True)
    original=evaluator.ensure_offline_evaluation_image
    def ensure(**kwargs):
        value=original(**kwargs)
        if kwargs['milestone_id']!='sweflip_final':return value
        image,milestone,closure,effective=value
        base=json.loads(subprocess.check_output(['docker','image','inspect',image],text=True))[0]
        if not base['Config'].get('Entrypoint'):return value
        alias=evaluator._bind_local_image_alias(base['Id'],'final-launch-parent')
        recipe='FROM '+alias+'\nENTRYPOINT []\nCMD ["tail", "-f", "/dev/null"]\n'
        digest=hashlib.sha256(recipe.encode()).hexdigest();directory=audit/digest;directory.mkdir(exist_ok=True);(directory/'Dockerfile').write_text(recipe)
        tag='sweflip-infra/final-launch:'+digest[:24]
        if subprocess.run(['docker','image','inspect',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
            subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,str(directory)],check=True,stdout=subprocess.DEVNULL,timeout=180)
        derived=json.loads(subprocess.check_output(['docker','image','inspect',tag],text=True))[0]
        assert derived['RootFS']['Layers']==base['RootFS']['Layers'],'Launch correction must not change filesystem layers'
        record={'reason':'baked image retained bash ENTRYPOINT; official evaluator passes tail as CMD, causing bash to interpret a binary','base_image_id':base['Id'],'effective_image_id':derived['Id'],'original_entrypoint':base['Config']['Entrypoint'],'entrypoint':derived['Config']['Entrypoint'],'filesystem_layers_identical':True,'solver_modified':False,'snapshot_or_source_or_tests_or_scoring_modified':False}
        (directory/'receipt.json').write_text(json.dumps(record,indent=2))
        return(tag,milestone,closure,derived['Id'])
    evaluator.ensure_offline_evaluation_image=ensure
    merge=evaluator.PatchEvaluator._merge_manifest_upserts
    def final_manifest(self,base_suffix='end'):
        if self.milestone_id!='sweflip_final':return merge(self,base_suffix)
        _,overlay=self._load_and_validate_snapshot_metadata()
        git=['docker','exec',self.container_name,'git','-c','safe.directory=/testbed','-C','/testbed']
        head=subprocess.check_output([*git,'rev-parse','HEAD'],text=True).strip()
        expected=subprocess.check_output([*git,'rev-parse','milestone-sweflip_final-'+base_suffix],text=True).strip()
        assert head==expected,'Final raw state must equal the baked stage tag'
        with tarfile.open(self.patch_file)as archive:
            members={m.name.removeprefix('./'):m for m in archive.getmembers()}
            for path in overlay.upserts:
                member=members[path];assert member.isfile()
                digest=hashlib.sha256(archive.extractfile(member).read()).hexdigest()
                actual=subprocess.check_output(['docker','exec',self.container_name,'sha256sum','/testbed/'+path],text=True).split()[0]
                assert actual==digest,'Manifest must remain exact agent bytes: '+path
        for key in ['manifest_merged_count','manifest_agent_added_count','manifest_evaluator_missing_count','manifest_conflict_files_count','manifest_conflict_hunks_count']:self._eval_meta[key]=0
        self._eval_meta.update(manifest_agent_exact_count=len(overlay.upserts),manifest_agent_authoritative_paths=[],manifest_evaluator_base=head,manifest_evaluator_head=head,manifest_base_reason='derived-final-raw-tag')
        (audit/('manifest-'+base_suffix+'.json')).write_text(json.dumps({'raw_tag':expected,'prepared_head':head,'environment_manifest_delta':False,'exact_agent_upserts':sorted(overlay.upserts),'snapshot_sha256':hashlib.sha256(self.patch_file.read_bytes()).hexdigest(),'reason':'Derived final stage tags are raw reference states, with no separate environment preparation commit; standard resolver only recognizes upstream commit subjects'},indent=2))
        return True,''
    evaluator.PatchEvaluator._merge_manifest_upserts=final_manifest
