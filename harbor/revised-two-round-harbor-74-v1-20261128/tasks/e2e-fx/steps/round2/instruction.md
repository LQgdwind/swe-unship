## Task Description
Update the `fx` spreadsheet-formula toolkit in two focused ways: implement the formula-range normalization feature deferred from round one, and discontinue outbound A1-to-R1C1 translation while retaining inbound R1C1-to-A1 translation.

Round one omitted `fixFormulaRanges` and its implementation. This round must add that original functionality as a working public API. Separately, the two existing outbound translation entrypoints become callable compatibility tombstones. These changes must not remove R1C1 tokenization, standalone reference parsing or stringification, or inbound translation.

Keep the existing Node 20, offline, dependency-free packaging. `/app/fx.js` must remain a CommonJS module whose export is the public API object. Retain `/app/setup.sh`, runnable using `bash ./setup.sh`; no build or transpilation step is required.

## Requirement Changes
Implement `fx.fixFormulaRanges(formula: string, options?): string`. It returns a normalized formula with the original normalization semantics:

- Put reversed rectangular ranges into top-left order. Preserve the association between each coordinate and its absolute or relative lock when reordering endpoints; independently locked rows and columns must not acquire different locks.
- Uppercase lowercase A1 cell references.
- Single-quote sheet prefixes that would otherwise be ambiguous because they resemble cell or column references, including the bare `C`, `R`, and `RC` forms.
- Canonicalize structured-reference syntax by removing surrounding syntactic whitespace and restoring canonical section-keyword capitalization.

Normalization must remain usable after outbound translation is retired. Implementing only a placeholder export or retirement error for the deferred normalizer is insufficient.

Retire successful conversion through both `fx.translateFormulaToR1C1(formula, anchorCell)` and `fx.translateTokensToR1C1(tokens, anchorCell)`. Keep both exports present and callable. For their supported historical calls, each must synchronously throw an actual JavaScript `Error` whose `name` is `Error` and whose message is exactly `A1-to-R1C1 translation has been retired`, rather than return a translated formula or token array.

The supported formula cases include absolute references, relative references, independently locked rows and columns, sheet-qualified references, and rectangular ranges. The direct token entrypoint must reach its retirement behavior when called with supported token lists produced by the public tokenizer; retiring only the formula wrapper is insufficient.

Removing an export, replacing it with a non-callable value, returning a rejected promise, or throwing a plain object does not satisfy the tombstone contract. This change introduces no additional malformed-input validation, error-precedence, function-reflection, or undocumented-option requirements. No particular private helper or internal module organization must remain.

## Features to Preserve
Preserve the original public behavior outside the two retired outbound entrypoints, and complete the deferred normalizer as specified above. In particular:

- Inbound formula translation continues to resolve R1C1 references against the supplied A1 anchor. References outside sheet bounds wrap by default. With `options.wrapEdges === false`, an out-of-bounds reference becomes `#REF!` within the returned formula instead of wrapping.
- Inbound token translation remains directly callable and returns converted tokens. Keeping only the formula convenience API is insufficient.
- `tokenize` retains ordinary A1 recognition and its `r1c1` option. R1C1 mode continues to recognize relative references and rectangular R1C1 ranges. With default reference merging, a rectangular reference remains one range token. A leading equals sign remains a separate `fx_prefix` token, and token values retain their source spelling.
- Standalone R1C1 reference parsing and stringification remain available independently of outbound translation. Preserve qualified-reference context, mixed absolute/relative coordinate representation, and existing named-reference handling.
- Retain the original tokenizer options, token locations, reference merging, token stringification, AST parsing, A1 and structured-reference APIs, column conversions, range-bound utilities, type guards, and constants. Their original semantics remain binding, including literal handling, operator precedence, missing call arguments, arrays, `LAMBDA`, `LET`, and correct acceptance and rejection by type guards.

Successful outbound A1-to-R1C1 conversion is expressly excluded from preservation. Do not expand this retirement into unrelated API changes or additional removal boundaries.

## API Contract
`require('/app/fx.js')` returns the public API object. Preserve these interfaces and observable results:

- `fixFormulaRanges(formula: string, options?): string` returns the normalized formula described above. Reordering a range must preserve coordinate-lock associations. Structured-reference normalization concerns reference syntax, not arbitrary whitespace elsewhere in the formula.
- `translateFormulaToR1C1(formula, anchorCell)` and `translateTokensToR1C1(tokens, anchorCell)` remain functions and synchronously throw the specified retirement `Error` for the supported calls. Their former successful return values are no longer required.
- `translateFormulaToA1(formula: string, anchorCell: string, options?): string` returns an A1 formula string, retaining default sheet-edge wrapping and the `wrapEdges: false` behavior.
- `translateTokensToA1(tokens, anchorCell, options?): Token[]` returns converted tokens in formula order with the established observable token types and values. No additional metadata or mutation guarantee is introduced.
- `tokenize(formula: string, options?): Token[]` retains `r1c1: false` and `mergeRefs: true` as defaults. Enabling R1C1 recognition does not enable outbound translation.
- `parseR1C1Ref(ref: string): object | undefined` retains its existing `{context, range}` or `{context, name}` envelope. Range coordinates use `r0`, `c0`, `r1`, `c1` and the corresponding absolute flags. Absolute coordinates are zero-based; relative components store literal offsets. Existing named-reference fallback remains supported.
- `stringifyR1C1Ref(refObject): string` retains the existing serialization of supported reference objects, including context and absolute/relative notation.

Token, AST, and reference results continue to be judged by their JSON-normalized observable structure, not by a required internal class or implementation strategy.
