## Task Description

Retire divergent-history integration from `Worktree.Merge` while preserving fast-forward merging and explicit conflict-resolution workflows. Applications that require reviewable integration must be able to reject divergence without receiving an automatically synthesized merge commit or a partially merged working tree.

Keep the public merge operation available. With empty merge options, a clean worktree, and existing HEAD and target commits that share a common ancestor but are not ancestors of one another, reject the operation using the existing `ErrFastForwardMergeNotPossible` sentinel. This applies whether the changes could be combined cleanly or would conflict. Callers remain responsible for constructing integration contents or preparing resolution state explicitly.

## Requirement Changes

Replace automatic three-way integration at this divergence boundary with transactional rejection. Do not create an automatic merge commit, combine incoming contents with local contents, prepare conflict markers, install conflict-stage index entries, or initiate merge continuation.

The rejection applies to independent changes across files, including nested additions, as well as separated edits within one file. It also applies to overlapping content changes, delete-versus-modify disagreements, differing independent additions at the same path, and file-versus-directory clashes in either orientation. Repeated content does not change the rejection boundary. When clean incoming changes coexist with conflicting changes elsewhere, reject the entire operation rather than integrating the clean paths.

For these rejected operations:

- Preserve the resolved HEAD hash.
- Preserve working-file bytes and the existing file/directory layout at the affected and independently changed paths.
- Preserve semantic index entries: path, stage, blob hash, and mode. Index entry ordering is not part of this guarantee.
- If `.git/MERGE_HEAD` is absent before the call, leave it absent afterward.

Returning `ErrMergeConflicts` after preparing a workspace is no longer the behavior for this boundary. Retain the existing exported identifiers, including that sentinel, rather than removing public symbols alongside the retired capability.

## Features to Preserve

Preserve successful fast-forward HEAD advancement with `&MergeOptions{}`: when the target is a descendant of the current HEAD, return success and advance resolved HEAD to the target. This task does not introduce an additional guarantee that this path updates working-file contents or index entries. Merge with empty options must remain usable without repository user configuration.

Preserve dirty-worktree rejection for an unstaged modification to a tracked file, including when the histories otherwise diverge. Return `ErrUncommittedChanges`, not the divergent-history rejection sentinel, and leave the locally modified bytes intact. This requirement does not introduce a broader classification of every possible dirty state.

Preserve explicit conflict resolution through `Add`, independently of whether `Merge` can create the conflict state. For an existing file represented by ancestor, ours, and theirs index entries at stages 1, 2, and 3, re-staging resolved working-file contents must succeed, remove all conflict entries for that path, and leave exactly one stage-0 entry whose blob contains the resolved contents. Conflict entries supplied through the public repository index interface remain supported.

Preserve `Commit` continuation from explicitly prepared `.git/MERGE_HEAD` state on the worktree filesystem. With valid HEAD and target commits, changed staged contents, ordinary default parent selection, and valid explicit signatures, committing must succeed, advance HEAD, create exactly two parents ordered as the previous HEAD followed by the target, and remove the continuation file. This workflow must not depend on `Merge` producing that file.

Keep existing checkout behavior unchanged. Status queries must also remain usable after merge rejection. Preserve `Status.File` semantics: looking up an absent path inserts and returns a non-nil entry with both worktree and staging status set to `Untracked`, so the resulting status map is not clean. This lookup behavior must not be confused with a requirement for rejected merges to prepare conflict state.

Divergent merge rejection preserves the pre-call working tree and index, including local file contents and existing ordinary entries. Only automatic integration, conflict preparation, and automatic merge-commit production are retired. Explicitly prepared conflict resolution and continuation through Add and Commit remain supported.

## API Contract

Retain `func (w *Worktree) Merge(target plumbing.Hash, opts *MergeOptions) error`. The changed contract is specifically for `opts = &MergeOptions{}`, a clean worktree, valid existing commits, a common ancestor, and neither tip ancestral to the other. Empty options retain the zero-valued `FastForwardMerge` strategy designation. The rejection error must satisfy `errors.Is(err, git.ErrFastForwardMergeNotPossible)`. Fast-forward success returns `nil`; the retained unstaged tracked-file rejection must satisfy `errors.Is(err, git.ErrUncommittedChanges)`.

Retain `func (w *Worktree) Add(path string) (plumbing.Hash, error)` and its existing return contract, including successful replacement of explicit conflict stages by the resolved stage-0 blob.

Retain `func (w *Worktree) Commit(msg string, opts *CommitOptions) (plumbing.Hash, error)`. Successful explicit continuation returns the new commit hash and a nil error. Read the target hash as plain text from `.git/MERGE_HEAD` using the same `billy.Filesystem` exposed for working files, not from a reference in the repository backend.

Do not add new guarantees for nil merge options, unsupported strategies, unrelated histories, malformed continuation files, exact error strings, timestamps, storage identity, or object-store allocation. The task constrains observable behavior, not private helper names, algorithms, or unused imports.
