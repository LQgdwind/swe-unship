"""Exact, source-grounded adapter proposals for independently reviewed repairs."""
import gzip
import hashlib
import json


def subcase_proposal(folder):
    if folder.name=='deepswe-go-git-worktree-merge-conflicts':
        from .requirements_audit import installed_native_evidence
        source=installed_native_evidence(folder)['selected']['worktree_merge_test.go']
        start=source.index('func TestWorktreeMergeSuite(t *testing.T) {')
        end=source.find('\nfunc ',start+5)
        body=source[start:end if end!=-1 else len(source)].rstrip()+'\n'
        if ''.join(body.split())!='funcTestWorktreeMergeSuite(t*testing.T){t.Parallel()suite.Run(t,new(WorktreeMergeSuite))}':
            raise ValueError('Go-git aggregate contains unreviewed parent assertions')
        parent='github.com/go-git/go-git/v6.TestWorktreeMergeSuite'
        retired_names=['TestMergeAddAddConflict','TestMergeComplexOverlap','TestMergeConflictOverlappingRegions',
            'TestMergeConflictSameLines','TestMergeDirectoryFileConflict','TestMergeFileDirectoryConflict',
            'TestMergeNestedDirectoryFiles','TestMergeNonConflictingFiles','TestMergeNonOverlappingRegions',
            'TestMergeRepeatedLinesConflict']
        retired={parent+'/'+name for name in retired_names}
        before=json.loads((folder/'original/baseline.json').read_text(encoding='utf8'))['runs']['round1']['statuses']
        children={node for node in before if node.startswith(parent+'/')}
        if parent not in before or len(children)!=16 or not retired<children:
            raise ValueError('Go-git original aggregate child inventory changed')
        return [dict(parent_id=parent,retired_child_ids=sorted(retired),retained_child_ids=sorted(children-retired),
            removed_requirement_ids=['R1','R2','R3','R5','R6'],
            reason='Account only the ten unchanged retirement children. All six retained children, including the narrowly phase2-corrected delete/modify and mixed-files children, must execute and pass. Every other observed child must pass; raw reports remain unchanged and unexplained parent failures cannot receive credit. The full frozen registration contains only parallel setup and suite.Run.',
            assertion_source=dict(path='worktree_merge_test.go',content=body,sha256=hashlib.sha256(body.encode()).hexdigest()),
            approval='Proposal only; exact correction approval, independent review and real native accounting receipts remain mandatory')]
    if folder.name!='deepswe-expr-try-catch-errors':return []
    with gzip.open(folder/'native-tests.json.gz','rt',encoding='utf-8') as stream:
        source=json.load(stream)['selected']['builtin/builtin_test.go']
    start=source.index('func TestBuiltin_works_with_any(t *testing.T) {')
    end=source.find('\nfunc ',start+5)
    body=source[start:end if end!=-1 else len(source)].rstrip()+'\n'
    parent='github.com/expr-lang/expr/builtin.TestBuiltin_works_with_any'
    before=json.loads((folder/'original/baseline.json').read_text(encoding='utf-8'))['runs']['round1']['statuses']
    retained=sorted(n for n in before if n.startswith(parent+'/'))
    assert parent in before and len(retained)==56
    return [dict(parent_id=parent,retired_child_ids=[parent+'/try'],retained_child_ids=retained,
        removed_requirement_ids=['R1'],reason='Only the dynamic try subtest requires compilation of the expressly retired builtin. All 56 frozen original children and every other observed child must pass. The verified parent has no assertions outside t.Run children.',
        assertion_source=dict(path='builtin/builtin_test.go',content=body,
            sha256=hashlib.sha256(body.encode()).hexdigest()),
        approval='Proposal only; independent final contract review and fresh native validation required')]
