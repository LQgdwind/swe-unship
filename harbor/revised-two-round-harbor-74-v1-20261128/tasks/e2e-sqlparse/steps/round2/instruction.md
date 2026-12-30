## Task Description
Update the existing `sqlparse` package to restore array-index introspection and retire classic reindentation. The array-index accessor was deferred from the preceding implementation and must now work with identifiers produced by the parser. Independently, consolidate supported pretty-printing on the existing aligned layout: callers requesting classic layout must receive an explicit error rather than a silently substituted format.

Keep `sqlparse` a non-validating SQL parser. It must continue to tokenize, group, split, and re-emit SQL without executing it or requiring syntactically valid SQL. Make these changes within the existing package while preserving unrelated public behavior.

## Requirement Changes
Restore `sqlparse.sql.Identifier.get_array_indices()`. It must return an iterator yielding one list of tokens for each array-index expression, in source order. Each list contains the expression inside its square brackets, without the enclosing delimiters. Return tokens rather than strings, preserving their types, whitespace, and grouped expressions, including operations and function calls. Multiple subscripts produce multiple lists. Empty brackets produce an empty list, while an identifier without subscripts produces no items. The accessor must work on parsed identifiers, including qualified and aliased names. No particular private token-tree layout is required.

Retire classic reindentation through the following public entry points:

- An otherwise valid `sqlparse.format` request with `reindent=True` must raise `sqlparse.exceptions.SQLParseError` with the exact message `Classic reindentation is no longer supported`.
- An otherwise valid request with `indent_columns=True` must raise the same exception and message. This applies whether `reindent` is omitted or explicitly set to `False`; the former implicit activation of classic layout is no longer supported.
- Classic requests remain rejected when combined with other valid formatting options, including `comma_first` or `reindent_aligned`. Do not return classic output or silently switch to aligned output.
- Continue recognizing the CLI flags `-r` and `--reindent`, but report their use through the existing invalid-options runtime-error boundary, not as an unrecognized argument. Combining them with another valid transformation does not make the classic request acceptable.

Reject retired CLI options before opening a writable destination. On such rejection, preserve in-place input files and existing output files byte-for-byte, and leave a previously absent output destination uncreated. This change does not otherwise redefine unrelated input, argument, or filesystem errors.

## Features to Preserve
Keep aligned formatting available through `reindent_aligned=True` and CLI `-a`/`--reindent_aligned`, with its existing output layout. It right-aligns major clause keywords and aligns select-list continuations beneath the first item. Plain formatting must continue to work when classic mode is omitted or disabled and `indent_columns` is not enabled.

Preserve the other SQL transformations and their existing behavior, including keyword and identifier casing, comment and whitespace stripping, arithmetic-operator spacing, string truncation, and supported output formats. Do not introduce new restrictions on modifiers merely because they were also usable with classic layout.

Keep the existing parsing, streaming, splitting, lexer, token model, navigation, grouping, and accessor contracts. In particular, restoring the array accessor must not disrupt subscript grouping, qualified-name or alias resolution, operation and function grouping, or faithful SQL round-tripping. Retain the parser’s existing resource limits and error behavior.

Preserve non-classic CLI options, stdin and file inputs, multiple-file behavior, output-file selection, and in-place rewriting. Supported plain, transformed, and aligned requests must still write to their selected destinations successfully. Keep installation and imports working offline without third-party runtime dependencies, and retain the `python -m sqlparse` entry point.

These changes concern the specified public behavior; they do not require deleting a particular internal filter class or imposing a new internal execution architecture.

## API Contract
`Identifier.get_array_indices()` takes no arguments beyond the instance and returns an iterator of token lists. It must expose index expressions from the retained parse/grouping API without flattening grouped expressions into strings or discarding interior whitespace. There is no new accessor-specific error contract; existing non-validating parsing behavior remains in force.

`sqlparse.format(sql, encoding=None, **options)` remains the formatting entry point and returns a string for supported requests. For otherwise valid retired requests, it raises `SQLParseError` with exactly `Classic reindentation is no longer supported` and returns no formatted result. Preserve existing option-validation behavior and precedence. Invalid option values must not simply be relabeled as retirement errors: for example, `reindent=2` must still raise `SQLParseError` with `Invalid value for reindent: 2`.

The CLI remains `python -m sqlparse [OPTIONS] FILE [FILE ...]`, with `-` selecting stdin. A retired classic-mode request reaching option validation must exit with status `1`, emit no formatted stdout, and write exactly `[ERROR] Invalid options: Classic reindentation is no longer supported` followed by one newline to stderr. This applies to stdout, output-file, and in-place destinations, subject to the destination-preservation requirements above.

Successful CLI formatting must continue to write the formatting result verbatim, without appending a trailing newline. Keep status `0` for success, status `2` for argparse usage errors, and the existing status `1` reporting for unrelated runtime errors.
