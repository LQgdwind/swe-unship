## Task Description

Add file-based JSON input to `jp`, and make it a restricted-query CLI by retiring array-slice syntax from its supported JMESPath language. The goal is a smaller query surface for embedded consumers: callers may select individual array positions or use projections and filters, but may no longer use Python-style slice bounds and strides.

The changed public boundary is `/app/jp [options] <expression>`. Slice expressions must fail rather than evaluate successfully. Keep the remaining CLI query language and its stdin, output, and error behavior intact; add file input as specified below. This task does not establish a new contract for the repository’s Go library APIs or require any particular parser, interpreter, or AST representation.

## Requirement Changes

Implement the file-input capability deferred from the first round: `-f <path>` and `--filename <path>` read JSON from the named file instead of stdin. Both options must work before or after the expression. File input must use the same evaluator, output modes, and error conventions as stdin input.

Remove support for bracket slice syntax containing slice separators. This includes bounded intervals, omitted bounds, negative bounds, bounds outside the subject’s range, and positive or negative strides. The removal applies wherever slice syntax occurs in an expression, including within projections and before subsequent projection continuations.

Treat slicing as unavailable syntax, not as an operation whose result depends on its runtime subject:

- Reject slices on arrays and non-arrays alike. A non-array subject must not turn a slice into a successful `null` result.
- Reject slices within a projection even when the outer collection is empty and its continuation would not execute.
- Reject slices in operands that runtime boolean short-circuiting would otherwise leave unevaluated.
- Do not substitute a successful `null`, empty array, unchanged input, or intermediate projection result for rejection.

For a retired slice expression supplied with valid JSON input, the CLI must exit with a non-zero process status and write a nonempty diagnostic to stderr. Neither the diagnostic wording nor the particular non-zero status is prescribed.

This is not a ban on colon characters or bracket-based expressions. Multiselect-hash separators and colons within double-quoted identifiers remain valid. Ordinary indexes, wildcards, filters, flattening, pipes, and the `reverse` function remain supported.

## Features to Preserve

Preserve existing non-slice CLI query behavior, including these adjacent boundaries:

- Ordinary array indexing supports nonnegative positions and negative positions counted from the end. Out-of-range indexes in either direction succeed with JSON `null`. Indexing remains available both at the top level and within projections.
- List projections apply their continuation to each element, retain input order, and drop results that are `null`, including missing fields and unsuccessful indexes into empty inner arrays. Nested projections retain nested array shape rather than implicitly flattening. A list wildcard applied to a non-array yields `null`.
- Projection continuations retain chained field access, ordinary indexes, wildcards, filters, and multiselect lists and hashes. A pipe stops the current projection and passes the assembled result as one value to its right-hand expression, allowing indexing, filtering, or function application over that whole result.
- Filters continue through subsequent subexpressions and work independently inside outer projections. Flattening merges one array level and remains composable at the top level, inside projection workflows, and through repeated flatten operators. Object wildcards remain available; their result order is unspecified.
- Field access, missing-field null results, double-quoted identifiers, multiselect structures, JSON literals, raw string literals, the current node, grouping, comparisons, and boolean operators retain their existing semantics. Equality is type-sensitive; ordering comparisons require numeric operands. The binary operators `&&` and `||` return operands rather than coerced booleans, while unary `!` returns the boolean negation of its operand’s truthiness. `&&` binds more tightly than `||`. Null, false, and empty strings, arrays, and objects are falsy; numeric zero remains truthy. Backtick literals must contain valid JSON rather than implicitly converting bare words into strings.

Keep existing built-in functions and their established CLI argument and return semantics: string operations, numeric operations and aggregates, conversions, sorting, expression-reference functions, type inspection, object operations, and null selection. In particular, `reverse` remains usable for arrays and strings, `length` counts Unicode code points for strings, `sort_by` remains stable for equal keys, and `map` retains null entries unlike projections. `keys` and `values` have unspecified ordering; `merge` gives later objects precedence. Preserve the existing empty-container results and the ability to compose functions, filters, projections, multiselects, and pipes.

These preservation requirements concern the CLI’s existing JSON-input behavior, not an expanded contract for arbitrary Go runtime values or library internals.

## API Contract

The command remains `/app/jp [options] <expression>`, accepting JSON input from stdin by default. Options may appear before or after the expression:

- `-c`, `--compact`: emit compact JSON instead of pretty-printed JSON.
- `-u`, `--unquoted`: emit a final string result without surrounding JSON quotes; non-string results still use normal JSON serialization.
- `-f <path>`, `--filename <path>`: read JSON from the named file instead of stdin. File input must support the same query evaluation, pretty and compact JSON formatting, unquoted string output, and error conventions as stdin input.

Successful evaluation exits with status `0`. Normal output is serialized JSON followed by a single trailing newline. Default formatting uses two-space indentation; compact formatting has no insignificant whitespace. Object keys are emitted in lexicographic order in both modes. Integral numbers print without a decimal point, fractional numbers retain their fraction, and null results print as JSON `null`. Unquoted string output also ends with a newline.

A valid non-slice expression that matches nothing remains a successful null result, not an error. Malformed expressions, unknown functions, incorrect function argument types or arity, invalid JSON input, and a missing expression argument continue to produce a non-zero status and a nonempty stderr diagnostic. File-input failures follow the same non-zero-status and nonempty-stderr convention. Exact diagnostic text and specific failure status values are not prescribed.

Keep the existing Go, standard-library-only offline build boundary and the executable `/app/setup.sh` entry point that produces `/app/jp`. No additional public library signatures or internal representation guarantees are introduced.
