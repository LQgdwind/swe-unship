## Task Description

Simplify the YAML Path query language by retiring embedded function-style keyword selectors. Structural addressing, comparison filters, and collectors remain supported ways to select data. This change removes a selection capability; it must not replace retired operations with different successful results.

Separately, complete the original `yaml-set` explicit value-format selection deferred from round one. This restoration is independent of the selector retirement.

The observable retirement boundary is the installed `yaml-get` command, using either `-p` or `--query`, against valid, non-empty YAML documents. Keep this change narrowly separated from ordinary data-key lookup and the surrounding supported path syntax.

## Requirement Changes

Restore `yaml-set -F`/`--format` with the original formats `bare`, `boolean`, `default`, `dquote`, `float`, `folded`, `int`, `literal`, and `squote`:

- `bare` requests plain scalar representation when possible.
- `boolean`, `float`, and `int` produce their named scalar types.
- `dquote` and `squote` force strings with the corresponding quoting style.
- `literal` and `folded` use their corresponding YAML block scalar styles.
- Explicit `default` uses the same native inference as omission of the option.

Implicit default inference, empty-string handling, and all other original `yaml-set` modes remain supported.

Remove support for function-style selectors named `has_child`, `max`, `min`, `name`, `parent`, `distinct`, and `unique`. Queries containing these selectors must fail with a non-zero process exit status rather than successfully returning values or empty output.

The removal includes parameterized and parameterless forms, inverted function selection, and composition with other path constructs. In particular, rejection must cover named-child membership and its inversion; named-field and parameterless extrema, including inversion; key-name projection; ancestor projection with omitted or explicit step counts; and named-field or parameterless distinct and singleton selection, including inverted singleton selection. These are boundaries of the retired capability, not requirements to reproduce its former evaluation rules.

A retired selector must also be rejected when followed by further child access or contained within a parenthesized collector. Using `--query` instead of `-p` must not bypass rejection. Returning the addressed value instead of performing a retired projection is not an acceptable substitute for failure.

Do not prohibit ordinary mapping keys merely because their text matches a retired function name. The change concerns function-selector syntax, not reserved data names.

## Features to Preserve

Preserve the following retirement-adjacent behavior:

- Ordinary scalar mapping entries named `has_child`, `max`, `min`, `name`, `parent`, `distinct`, and `unique` remain directly addressable and return their stored values successfully.
- Exact comparison filters remain usable on arrays of mappings, including subsequent child access. Return the matching children without including non-matching records or losing result multiplicity. Preserve existing multi-level comparison chaining, comparison after an index, array-of-mappings pass-through, and deep traversal followed by comparison and child access.
- In-range positive and negative array indices continue to select individual elements. Negative indexing remains compatible with child access on the selected mapping. Explicit `[start:stop]` array slices retain their half-open range semantics, including an explicit zero start, and select a single list result rather than separate element results. This task adds no omitted-endpoint or out-of-range guarantees.
- The `*` structural wildcard continues to match immediate children and allow subsequent child access. Deep traversal with `**` continues to find named descendants at different nesting depths. Adjacent repeated deep-traversal segments remain invalid and must produce a non-zero exit status; this does not introduce a broader restriction on other traversal arrangements.
- Parenthesized collectors remain supported for whole arrays and specific indexed elements. Addition with `+` combines gathered elements, subtraction with `-` removes matching values, and intersection with `&` retains common values. Operators join parenthesized groups and chain left to right, including addition followed by subtraction or intersection. Non-empty collector results remain a single virtual list. A disjoint intersection or subtraction that removes every element remains a no-match error, not a successful empty-array result. No additional ordering guarantee is introduced for whole-array collector operations.
- Dot and forward-slash structural paths remain usable with explicit `-t dot` and `-t fslash`, including forward-slash paths containing array indices. Quoting a literal key containing a dot must keep the dot within the key rather than treating it as a structural separator. Ordinary retrieval through `--query` remains successful.

Keep existing non-retired command behavior intact. This retirement does not remove comparison-based mutation, alias and anchor handling, serialization, frontmatter handling, merging, validation, or diffing. In particular, similarly named merge options are not embedded function selectors and are not removed by this change. Preserve these existing API boundaries without adding unrelated capabilities.

## API Contract

The query interface is `yaml-get -p YAML_PATH YAML_FILE`, with `--query` as the equivalent query-option spelling. The query option remains required. Existing path-separator options remain available; the CLI's `--pathsep` default remains `dot`.

For supported matching queries, exit successfully and retain the existing output shape: scalar matches print as bare values, one result per line; mapping and list matches print as JSON, one complex result per line. Explicit array slices and collector expressions each produce a single JSON array line. Preserve multiplicity. Do not introduce new result-ordering or JSON-whitespace requirements.

For retired function selectors on valid, non-empty YAML documents, the required error signal is a non-zero integer process exit status. No particular non-zero number, diagnostic wording, or rejection-output format is prescribed. Existing no-match behavior remains unchanged, including successful empty output for an empty input document; this change does not extend the retirement contract to empty documents.

For explicit value formatting, support `yaml-set -g YAML_PATH -a VALUE -F FORMAT YAML_FILE` and the equivalent long option `--format`. A successful update must write the selected scalar value with the requested type or style while retaining the command's existing mutation and document-handling behavior. Omitting the format option and explicitly selecting `default` must retain the same native value inference.

These changes define CLI behavior. They do not prescribe a Python exception type, helper signature, enum layout, import alias, internal architecture, or the disappearance of any module attribute.
