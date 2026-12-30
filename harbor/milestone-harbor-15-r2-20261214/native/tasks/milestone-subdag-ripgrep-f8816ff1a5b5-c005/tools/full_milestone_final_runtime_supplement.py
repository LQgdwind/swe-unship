"""Config-only evaluator launch correction for the baked final images."""
import hashlib,json,subprocess,tarfile
from pathlib import Path

def _find_dubbo_maven_additions():
    for candidate in ['sweflip-infra/dubbo-maven-additions:v5', 'sweflip-infra/dubbo-maven-additions:20261116-v4']:
        p = subprocess.run(['docker', 'image', 'inspect', candidate], capture_output=True, text=True)
        if p.returncode == 0:
            return candidate, json.loads(p.stdout)[0]['Id']
    return None, None


def _find_ripgrep_vendor_additions():
    for candidate in ['sweflip-infra/ripgrep-once-cell:1.19.0']:
        p = subprocess.run(['docker', 'image', 'inspect', candidate], capture_output=True, text=True)
        if p.returncode == 0:
            return candidate, json.loads(p.stdout)[0]['Id']
    return None, None


def install(evaluator,audit_dir):
    audit=Path(audit_dir);audit.mkdir(parents=True,exist_ok=True)
    original=evaluator.ensure_offline_evaluation_image
    def ensure(**kwargs):
        value=original(**kwargs)
        image,milestone,closure,effective=value
        repo_name=kwargs.get('repo_name','')
        is_final=kwargs['milestone_id']=='sweflip_final'
        maven_tag,maven_id=(_find_dubbo_maven_additions() if repo_name.startswith('apache_dubbo_') else (None,None))
        rg_tag,rg_id=(_find_ripgrep_vendor_additions() if repo_name.startswith('BurntSushi_ripgrep_') else (None,None))
        if not is_final and not maven_id and not rg_id:
            return value
        base=json.loads(subprocess.check_output(['docker','image','inspect',image],text=True))[0]
        need_yarn_union=is_final and repo_name.startswith('element-hq_element-web_') and bool(milestone)
        need_cargo_union=is_final and repo_name.startswith('nushell_nushell_') and bool(milestone)
        need_entrypoint=is_final and bool(base['Config'].get('Entrypoint'))
        need_maven=bool(maven_id)
        need_rg_vendor=bool(rg_id)
        if not need_entrypoint and not need_yarn_union and not need_cargo_union and not need_maven and not need_rg_vendor:return value
        alias=evaluator._bind_local_image_alias(base['Id'],'final-launch-parent')
        lines=['FROM '+alias]
        if need_maven:
            mv_alias=evaluator._bind_local_image_alias(maven_id,'maven-validation-additions')
            lines.append('COPY --from='+mv_alias+' /maven-additions/ /root/.m2/repository/')
        if need_rg_vendor:
            rg_alias=evaluator._bind_local_image_alias(rg_id,'cargo-validation-additions')
            lines.append('COPY --from='+rg_alias+' /vendor-additions/ /opt/vendor/')
        if need_yarn_union:
            m_alias=evaluator._bind_local_image_alias(milestone,'final-yarn-milestone')
            lines.append('COPY --from='+m_alias+' /usr/local/share/.cache/yarn/v6 /usr/local/share/.cache/yarn/v6')
            if closure:
                c_alias=evaluator._bind_local_image_alias(closure,'final-serve-closure')
                lines.append('COPY --from='+c_alias+' /usr/local/lib/node_modules/serve /usr/local/lib/node_modules/serve')
                lines.append('RUN ln -sf /usr/local/lib/node_modules/serve/build/main.js /usr/local/bin/serve && ln -sf /usr/local/lib/node_modules/serve/build/main.js /usr/bin/serve && ln -sfn /usr/local/lib/node_modules/serve /usr/lib/node_modules/serve')
        if need_cargo_union:
            m_alias=evaluator._bind_local_image_alias(milestone,'final-cargo-milestone')
            lines.append('COPY --from='+m_alias+' /usr/local/cargo /usr/local/cargo')
            lines.append('COPY --from='+m_alias+' /usr/local/rustup /usr/local/rustup')
        if need_entrypoint:
            lines.extend(['ENTRYPOINT []','CMD ["tail", "-f", "/dev/null"]'])
        recipe='\n'.join(lines)+'\n'
        digest=hashlib.sha256(recipe.encode()).hexdigest();directory=audit/digest;directory.mkdir(exist_ok=True);(directory/'Dockerfile').write_text(recipe)
        tag='sweflip-infra/final-launch:'+digest[:24]
        if subprocess.run(['docker','image','inspect',tag],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
            subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,str(directory)],check=True,stdout=subprocess.DEVNULL,timeout=600)
        derived=json.loads(subprocess.check_output(['docker','image','inspect',tag],text=True))[0]
        if not need_yarn_union and not need_cargo_union and not need_maven and not need_rg_vendor:
            assert derived['RootFS']['Layers']==base['RootFS']['Layers'],'Launch correction must not change filesystem layers'
        record={'reason':'baked image launch/offline-cache parity correction','milestone_id':kwargs['milestone_id'],'base_image_id':base['Id'],'effective_image_id':derived['Id'],'original_entrypoint':base['Config'].get('Entrypoint'),'entrypoint':derived['Config'].get('Entrypoint'),'maven_additions_image':maven_tag,'ripgrep_vendor_additions_image':rg_tag,'yarn_cache_union_applied':need_yarn_union,'cargo_cache_union_applied':need_cargo_union,'filesystem_layers_identical':derived['RootFS']['Layers']==base['RootFS']['Layers'],'solver_modified':False,'snapshot_or_source_or_tests_or_scoring_modified':False}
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
