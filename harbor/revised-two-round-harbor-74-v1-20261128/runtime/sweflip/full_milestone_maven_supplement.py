"""Private evaluator-only Maven provider additions, with independent provenance."""
import hashlib,json
from pathlib import Path

def install(evaluator, audit_dir, additions_image_id):
    audit=Path(audit_dir);audit.mkdir(parents=True,exist_ok=True)
    alias=evaluator._bind_local_image_alias(additions_image_id,'maven-validation-additions')
    render=evaluator._render_offline_cache_overlay_dockerfile
    original_ref=evaluator.local_ref
    def local_ref(repo_name,milestone_id,*args,**kwargs):
        value=original_ref(repo_name,milestone_id,*args,**kwargs)
        if milestone_id.endswith('-eval-closure'):
            value+='-maven-additions-'+additions_image_id.removeprefix('sha256:')[:12]
        return value
    def recipe(*args,**kwargs):
        value='FROM '+alias+' AS maven_additions\n'+render(*args,**kwargs)
        value+='COPY --from=maven_additions /maven-additions/ /root/.m2/repository/\n'
        digest=hashlib.sha256(value.encode()).hexdigest();(audit/(digest+'.Dockerfile')).write_text(value)
        return value
    evaluator.local_ref=local_ref
    evaluator._render_offline_cache_overlay_dockerfile=recipe
    (audit/'supplement.json').write_text(json.dumps({'additions_image_id':additions_image_id,'solver_modified':False,'snapshot_modified':False,'tests_modified':False,'scoring_modified':False,'scope':'evaluation dependency supplement; extends captured runtime'},indent=2))
