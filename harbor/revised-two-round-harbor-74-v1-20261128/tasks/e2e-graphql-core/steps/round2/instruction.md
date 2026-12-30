## Task Description

Restore the middleware capability deferred from round one, and adopt an ordinary-double-quoted-string-only policy for submitted GraphQL queries and SDL. Retire triple-quoted block-string source input so that submitted strings no longer receive indentation-dependent interpretation.

The source-input retirement is a capability deletion, not a redesign of AST equality, printing, validation, execution, or public API organization. Ordinary string values, description metadata, constant collections, operation variables, and runtime argument delivery remain supported.

## Requirement Changes

Restore middleware wrapping rather than leaving the round-one pass-through behavior. `MiddlewareManager(*middlewares)` accepts functions and objects with a `resolve` method. Its `get_field_resolver(field_resolver)` wraps the resolver so middlewares run in registration order around it, using `middleware(next_fn, source, info, **args)`. Execution and the synchronous and asynchronous GraphQL entry points must use that chain for field resolution, preserving source, resolver info, and coerced arguments. The middleware return value is the wrapped resolver result; support synchronous and awaitable results. With no middleware, retain ordinary resolver behavior. Middleware is the deferred functionality being restored; it is separate from the block-string capability being retired.

When lexical scanning reaches an opening triple-double-quote delimiter outside a comment or an ordinary quoted string, reject it with `GraphQLSyntaxError`. The error's `positions` must contain the zero-based character offset of that opening delimiter in the original source body. Leading whitespace, comments, source names, and `Source.location_offset` must not rebase this offset.

This rejection applies to empty and nonempty block literals, including input containing formerly supported embedded-delimiter escapes. Do not reinterpret the delimiter as adjacent ordinary strings or defer the diagnostic to an embedded escape or closing delimiter.

Apply this boundary through `Lexer(Source(...)).advance()`, `parse_value`, `parse_const_value`, `parse`, `build_schema`, and `graphql_sync`. It covers standalone values, strings nested in compound constants, operation-variable defaults, SDL descriptions, and query arguments. Rejection must work for both string and `Source` inputs at the parsing, schema-building, and request-processing entry points, including the standalone value helpers.

Do not introduce an option that restores block-string acceptance. This retirement does not ban triple-quote content obtained by decoding valid ordinary-string escapes, or triple quotes appearing within comments. It also does not remove operation-variable syntax, constant collections, argument syntax, or descriptions written with ordinary quotes.

## Features to Preserve

Preserve the following existing behavior without extending the task into a broader API redesign:

- Ordinary quoted strings produce `StringValueNode` values with the existing decoding of escaped quotes, backslashes, slashes, control-character escapes, and fixed-width and variable-width Unicode escapes. Escaped quotes may decode to consecutive triple quotes. No exact value is required for the optional `StringValueNode.block` attribute.
- Ordinary quoted SDL descriptions continue to populate schema type metadata. Comments containing triple quotes remain ignored, and lexical advancement continues normally through subsequent punctuation, names, and end of input.
- Ordinary standalone `parse_value` and `parse_const_value` workflows remain supported with string inputs, including quoted strings and constant lists. Variables in constant values still raise `GraphQLSyntaxError`. Successful `Source`-valued standalone parsing is not an additional preservation requirement; the explicit `Source`-valued rejection boundary above remains mandatory.
- Preserve `Source`-valued document parsing, schema construction, and synchronous execution. Ordinary quoted arguments reach callable root fields exactly once with their decoded values. Operation defaults remain attached to the appropriate variable definitions, supply omitted runtime values, and allow explicit runtime overrides.
- `parse(..., no_location=True)` leaves ordinary-document nodes with `loc=None`. Ordinary `print_ast` output retains two-space block indentation, anonymous-query short form where applicable, no trailing newline, and stable parse/print round trips.
- AST equality remains structural and independent of source offsets or the presence of locations, for documents and their child fields. Structurally different fields and documents remain unequal. Visitor enter/leave traversal remains depth-first; removal and public-node replacement return edited trees without mutating the original trees.
- Direct and fragment selections sharing a response key merge their surviving subfields and resolve the shared object exactly once per request. Repeated scalar selections appear once. Literal and variable-controlled `@skip` and `@include` exclusions are applied before merging, including when the surviving object has an empty selection result.
- Distinct disjoint fragment cycles each produce one located `GraphQLError`, both independently and when present together, rather than duplicate errors for participating fragments. No particular cycle-message wording, diagnostic order, exclusive coordinate region, or exclusion of supplementary relevant locations is required.

Retain the existing integrated execution boundaries: nested objects and lists, literal and variable arguments, interface runtime resolution through `is_type_of`, enum input/output mapping, optional input omission, nested input defaults, and list/non-null coercion. Custom scalar literals must use their literal-input hook, runtime variables their runtime-input hook, and resolver results the output serializer. Preserve the transformed values delivered through that pipeline without imposing an exact input-hook call count.

Preserve serial left-to-right mutation execution. Once restored, middleware wraps each field resolution exactly once, with that field's before event preceding its after event and with response values unchanged when the middleware leaves them unchanged. Do not impose a total execution order or prohibit interleaving between query siblings.

Preserve non-null propagation to the nearest nullable parent, or to null root data when necessary. A failing nullable list item must not erase unaffected neighboring items. Execution diagnostics retain the full response path, including list indices, and source locations with integer line and column values. Preserve introspection through `__type`, `__schema`, and `__typename`, including type names, field information, and the query root type.

## API Contract

`Lexer.advance()`, `parse_value`, `parse_const_value`, `parse`, and `build_schema` raise `GraphQLSyntaxError` for retired source syntax and return no token, AST, or schema for that input. The error's `positions` is a single-element list identifying the opening delimiter. Exact retirement-error wording is not prescribed.

With a valid schema, `graphql_sync(schema, source, ...)` returns an `ExecutionResult` with `data is None` and exactly one `GraphQLSyntaxError` at that opening offset. It does not raise the parse error or invoke field resolvers. Schema validation precedes parsing: an invalid schema returns null data and nonempty `GraphQLError` diagnostics, not syntax diagnostics, without resolver invocation. Supplementary schema diagnostics are permitted; their wording and cardinality are not newly constrained. Document validation likewise precedes execution and prevents resolver invocation on invalid requests. Successful ordinary execution retains `errors is None`.

Keep `validate` returning a list of `GraphQLError`, or an empty list for valid documents, with `specified_rules` used when rules are omitted. Preserve detection of unknown fields and types, missing required field/directive arguments, undefined and unused variables, invalid scalar/composite selections, incompatible variable nullability, impossible fragment spreads, conflicting overlapping selections, and missing or unknown nested input fields. Independent unknown-type and unused-variable defects must remain independently reported under default validation and their individual public rules. Compatible variable uses and fragment conditions remain valid; defaulted directive arguments may be omitted. Retain located diagnostics where supported, offending-value information for type-invalid values, and field names in schema diagnostics about missing or incompatible interface fields. Other document-validation diagnostics need not follow a particular entity-name substring convention.

Keep `TokenKind.BLOCK_STRING` available as a public enum member. Preserve existing public imports and supported call shapes. No new reflection, internal-alias, module-layout, optional-block-flag, or manually constructed AST serialization policy is imposed; existing ordinary printing and structural-comparison behavior remains intact.
