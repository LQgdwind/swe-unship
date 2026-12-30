## Task Description

Make `all-repos-clone` a bootstrap-only command: initialize missing selected repositories, but leave existing Git checkouts alone. Users must be able to rerun repository discovery without synchronizing, replacing, or deleting workspaces containing local work. Updates, branch changes, remote changes, and deletion of existing checkouts become explicit user responsibilities outside this command.

This change concerns checkout processing in `all_repos/clone.py`, not a redesign of cloning or adjacent functionality. Preserve the installed commands, source and push interfaces, configuration format, documented options, and output formats at the retained boundaries below. Adjacent preservation is bounded by the supplied original assertions and the explicitly listed supported behaviors; it does not impose a whole-module correctness or repair obligation. The original task and frozen artifacts remain unchanged.

## Requirement Changes

Determine whether initialization is needed from actual checkout presence, not membership in previous inventories. Protect a valid independently created checkout just as one initialized by this command. Existing-checkout protection also applies when the same invocation initializes other missing selected repositories; a mixed selection must not reactivate synchronization of existing checkouts.

For an existing selected checkout, rerunning the command succeeds without fetching, resetting, switching branches, replacing its origin, or expanding remote-tracking refs because upstream state or configuration changed. Preserve its HEAD, active branch, existing default-branch tracking revision, local commits, locally committed files, uncommitted tracked contents, and untracked contents in these circumstances. A changed upstream default branch does not change the existing checkout's active branch or HEAD.

Accept a changed source URL for an existing selected name. Preserve its original origin and local state, while recording the newly configured URL in both inventories.

Retire deletion of repositories that cease to be selected and the associated ancestor-directory pruning. Source-dropped and excluded checkouts, active local branches, local-only commits, locally committed and untracked contents, HEADs, and existing parent directories within `output_dir` remain. Retention is successful behavior. Source-dropped names disappear from both inventories; excluded names remain in the full source inventory but not the selected inventory.

Enabling `all_branches` after initialization does not expand an existing checkout's fetched refs.

## Features to Preserve

Missing selected checkouts still initialize at the current upstream default branch and commit, with the configured origin and tracked contents. This applies initially, to later additions, and when a checkout has been removed from disk despite remaining in old inventories.

Preserve initial fetch scope: `all_branches: false` initializes only the upstream default branch; `all_branches: true` makes all upstream branches available as `origin/*` refs and checks out the default branch.

Preserve unanchored Python regex-search selection using `include` and `exclude`. Do not initialize missing rejected paths. Inventories describe current desired source and selection, not all retained checkouts.

Retain the supplied query, completion, autofix, sed, manual, source-adapter, and push-module assertions, including their retained sequential operations. Completion preservation concerns the specified Bash/Zsh script output, inventory binding, and Bash git-clone reference. This clone retirement does not add candidate-generation guarantees for particular command contexts or nonexistent repository paths, and does not certify runtime completion semantics. Preserve the adjacent sed filename-glob restriction, extended expressions, supplied symlink-skipping behavior, and committed/pushed results. These editing features must work on files already available in the checkout without requiring clone refresh. Preserve repeated editing on the same checkout. Retain the supplied interactive approval, denial, shell and quit assertions. Question-mark input must remain accepted without approving the pending edit, and a subsequent explicit decision still controls commitment. This clone retirement adds no separate help-text semantic certification or vocabulary requirement; the original task and any untested help obligation remain unchanged. Preserve manual editing's required repository and commit-message arguments. This Flip does not add a general text-only or binary-file preservation acceptance requirement; that limitation of the completed baseline is not repaired or certified by this task.

Preserve `from_cli` discovery: when `--repos` is omitted, invoke the supplied `find_repos` callback with the loaded configuration and use its returned repository paths. Run `apply_fix` on `all-repos_autofix_{branch_name}`. Preserve the original autofix commit author and exact message/footer. Merge-to-default pushes must create and push a merge commit; its subject is not prescribed. Preserve the supplied dry-run observations: display the would-be diff and commands while leaving upstream unchanged and omitting pushing. This clone retirement adds no separate certification or repair requirement for previously unobserved commit creation inside a disposable dry-run workspace.

Do not broaden this change into handling arbitrary non-checkout destinations, unrelated unmanaged files, branch pruning, or ref normalization. Preservation concerns observable Git state and file contents, not filesystem identity or a particular Git metadata layout.

## API Contract

The public entry point remains the installed `all-repos-clone` command. Preserve `-C` / `--config-filename` and `--color {auto,always,never}`. The config filename defaults to the value of `ALL_REPOS_CONFIG_FILENAME` if set, otherwise `all-repos.json`. Color defaults to `auto`, using stdout TTY status; `never` disables ANSI output. No new Python entry-point API or return type is required.

Keep the existing configuration keys and source/push contracts, including lazy credential resolution and token authentication on requests. Constructing credential settings remains permitted before resolution. Providing neither or both of `api_key` and `api_key_env` raises `ValueError` when the source or push operation resolves credentials, without issuing an HTTP request. When the sole selector names an absent environment variable, the operation must fail before HTTP, but no exact exception type is prescribed. Authentication must carry the correct credential on every request; an exact raw Authorization token is accepted as well as standard token-bearing schemes and correctly encoded HTTP Basic credentials. Resolve `output_dir` relative to the config directory. Defaults remain `include: ""`, `exclude: "^$"`, and `all_branches: false`.

After processing, write `repos.json` as the complete source mapping in source order, `repos_filtered.json` as only the selected mapping sorted by name, and an empty `.all-repos` marker.

Successful bootstrap-only reruns exit `0`, including upstream changes, source-URL changes, deselection, and changes to `all_branches`. Initialization fetch failure prints `Error fetching {destination_path}` to stdout, continues processing other repositories, and retains exit status `0`. No particular partial failed-checkout layout or incidental Git stderr is required.

Preserve the supplied configuration-rejection behavior: on non-Windows platforms, permissions must be exactly `0o600`; otherwise exit nonzero with stderr containing `{config_path} has too-permissive permissions, Expected 0o600, got 0o{actual:o}`. An unmarked output directory containing an unrelated regular file is rejected with `output_dir should only contain repos.json, repos_filtered.json, and directories`. Continue accepting an existing empty output directory, marker-managed output directories, and an unmarked legacy directory containing both inventory files and other directory entries. These are positive acceptance cases, not an exclusive list of permitted layouts. This clone retirement adds no separate repair or new acceptance requirement for other previously untested output-directory layouts.