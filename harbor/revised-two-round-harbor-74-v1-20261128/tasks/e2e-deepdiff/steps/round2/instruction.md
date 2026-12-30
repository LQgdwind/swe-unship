## Task Description

Update the existing `deepdiff` package in two focused ways: restore the original search exclusion controls deferred from round one, and retire regular-expression query mode from `DeepSearch` and its `grep` pipe facade.

Round one omitted `exclude_regex_paths` and `exclude_types` from the search requirements and implementation. This round must implement both controls for literal searches. Separately, callers explicitly requesting `use_regexp=True` must receive `ValueError` rather than successful regex-query results.

Regular expressions used to exclude traversal paths remain supported. They are distinct from the query mode being retired.

## Requirement Changes

- Restore `exclude_regex_paths` for `DeepSearch` and piped `grep`. Accept collections of regex pattern strings or compiled patterns. Match these patterns against traversal paths; matching paths must be omitted from reports and their subtrees must not be searched. Continue searching nonexcluded siblings.
- Restore `exclude_types` for both search entry points. Accept a collection of types. Objects of excluded types and their descendants must be excluded from both path and value reports, while nonexcluded objects remain searchable.
- A direct `DeepSearch(obj, item, use_regexp=True, ...)` call must raise `ValueError`. This applies regardless of whether the query would match a value or dictionary key, whether reporting is path-only or verbose, and whether case controls or exclusions are supplied. Empty objects and objects with no possible match must also reject the request.
- Evaluating `obj | grep(item, use_regexp=True, ...)` must likewise raise `ValueError`, including for empty objects and no-match searches. No additional construction-time requirement is imposed on an unevaluated `grep` facade.
- Omitting `use_regexp`, or explicitly passing `False`, must retain literal searching. Do not reinterpret regex-looking query text as a pattern.

The deferred functionality and the retired capability are separate: restore the exclusion controls without restoring regex-query results.

## Features to Preserve

All original requirements outside these explicit changes remain in force. Preserve the existing `DeepDiff`, `DeepHash`, `Delta`, serialization, path utilities, comparison callbacks and options, custom-object handling, and performance requirements.

Preserve the public imports `from deepdiff import DeepSearch, grep` and the existing literal-search behavior, including:

- Recursive searching through supported nested objects and containers.
- Default substring matching, dictionary-key/path matching, and the distinction between `matched_paths` and `matched_values`.
- `match_string=True` exact matching and the existing `strict_checking` behavior.
- Case-insensitive searching by default and case-sensitive searching when requested. Reported paths and values must retain their original form.
- Literal treatment of query metacharacters, including when `use_regexp=False` is explicit.
- Path-only reporting at `verbose_level=1` and path-to-value reporting at `verbose_level=2`. Verbose reports must contain the complete associated value, not merely the matching substring. Path-only results are governed by their contents, not an incidental concrete container type.
- `exclude_paths`, including exclusion of descendants beneath an excluded subtree while retaining searchable siblings.
- Equivalence between a literal piped search and the corresponding direct `DeepSearch` call, including forwarding the restored exclusion controls.

Apply the restored filters to path/key reports as well as value reports. Preserve normal result reporting for the nonexcluded portions of an object.

## API Contract

**Direct search:** `DeepSearch(obj, item, **kwargs)`, imported from `deepdiff`.

- Keep `use_regexp=False` as the default literal mode. Existing literal options remain available, including `verbose_level`, `case_sensitive`, `match_string`, `strict_checking`, and `exclude_paths`.
- Support `exclude_regex_paths=patterns`, where `patterns` is a collection of regex strings or compiled patterns. Use regex search against traversal paths to determine exclusions; these patterns filter paths rather than interpret the query item.
- Support `exclude_types=types`, where `types` is a collection of types. Excluded visited objects must contribute neither path nor value matches, and their descendants must not be searched.
- Return the existing dict-like search result for supported literal calls. Preserve `matched_paths` for matching keys/paths and `matched_values` for matching values, with the existing verbosity-dependent reporting.
- Raise `ValueError` when `use_regexp=True`, rather than returning regex-search results. No exact exception message is required.

**Pipe facade:** `obj | grep(item, **kwargs)`, with `grep` imported from `deepdiff`.

- For literal mode, forward the search options, including both restored exclusion controls, and produce a result equivalent to `DeepSearch(obj, item, **kwargs)`.
- When `use_regexp=True`, pipe evaluation must raise `ValueError`. No exact exception message is required.

This change does not prescribe a reflected constructor signature, private implementation structure, or internal-call prohibition. It adds no further error or timing requirements for the restored filters and does not remove regex support from unrelated APIs.
