## Task Description

Retire automatic negative-character-class synthesis from the `pest_meta` optimizer while retaining positive character-class coalescing. Downstream consumers must be able to observe negative lookahead followed by character consumption as ordinary expression nodes rather than as a specialized negative class.

This is an optimized-AST representation change, not a grammar-language change. Previously accepted expressions remain accepted, and their matching meaning must not change. Keep the existing public expression variants and the separate optimizations that use negative predicates for other purposes.

## Requirement Changes

Stop converting a `Seq` whose left operand is `NegPred` and whose right operand is `Ident("ANY")` into `OptimizedExpr::NegCharClass`. Return the ordinary optimized sequence and predicate nodes instead. Applicable positive normalization of the predicate operand must still occur.

The final representation must preserve these distinctions:

- An exact single-character terminal or an existing interval remains the operand of an ordinary negative predicate followed by `ANY`.
- A single case-insensitive terminal remains `Insens` inside that predicate; negative-class synthesis must not expand it into excluded letter-case ranges.
- Disconnected alternatives that do not benefit from positive coalescing remain a `Choice` in their existing order. This includes both disconnected character alternatives and disconnected combinations of a character and an interval. Do not collect or sort them merely because the predicate is followed by `ANY`.
- When positive coalescing merges adjacent characters or overlapping intervals into one interval, retain that normalized `Range` inside `NegPred`, with the surrounding sequence intact.
- When positive coalescing produces a multi-range `CharClass`, retain that positive class inside `NegPred`. Do not absorb its ranges into a negative class.

Declining the retired transformation is not an error. These inputs must return ordinary optimized trees rather than produce a rejection, panic, or diagnostic.

The removal boundary is negative-class synthesis only. It must not disable the coalescer as a whole, remove the public negative-class variant, or prohibit every optimization involving negative lookahead and `ANY`.

## Features to Preserve

Preserve the existing positive choice-coalescing contract:

- Qualifying alternatives include single-character `Str`, single-character `Insens`, `Range`, and existing positive `CharClass` expressions. Existing positive classes contribute their ranges to further coalescing.
- Merge overlapping, duplicate, subsumed, and adjacent ranges, sorting emitted ranges by ascending start code point. Character adjacency includes the existing Unicode-character behavior.
- Emit a coalesced result only when the merged range count is smaller than the original alternative count. A single singleton range simplifies to `Str`; a single interval with distinct endpoints simplifies to `Range`; a profitable disconnected result becomes `CharClass`.
- Preserve ASCII case expansion for qualifying positive case-insensitive alternatives. Nonalphabetic characters do not acquire letter-case alternatives. Case expansion does not bypass the profitability requirement.
- Empty strings, multi-character strings, multi-character case-insensitive strings, identifiers, and other nonqualifying expressions remain barriers to full-chain coalescing. Preserve existing partial coalescing of contiguous qualifying runs, including its three-alternative threshold, profitability boundary, recursive treatment of nested choices, and PEG ordering around nonqualifying alternatives.

Positive coalescing must continue within repetition, optional expressions, sequences, positive and negative predicates, and pushed expressions, including choices exposed by existing factoring. Preserve independent optimization of separate branches and rules, and the existing behavior for `Normal`, `Atomic`, and `Silent` rules. Existing atomic string concatenation remains unchanged; it does not make a multi-character terminal eligible for character coalescing. Preserve the coalescer’s existing exclusions for `WHITESPACE` and `COMMENT`.

Keep state-restoration behavior adjacent to coalescing. A choice branch containing `Push` retains `RestoreOnErr` around that branch, while a corresponding non-state-mutating literal branch does not gain restoration. Repetition containing a pushed child retains its restoration handling, and an optional literal without stack operations remains unwrapped. Qualifying restored terminals may still coalesce without retaining unnecessary restoration wrappers; restoration around a pushed branch must not be stripped as though that branch were a character terminal.

Preserve the separate atomic scanning optimization that turns supported repeated negative-lookahead/`ANY` scanning expressions into `Skip`, retaining the ordered stop strings and the existing supported identifier-inlining behavior. Also retain ordinary negative-expression boundaries: an identifier predicate operand and a literal suffix in place of `ANY` remain ordinary expression trees.

Preserve positive character-class coalescing through the public optimizer, including profitable ranges. Preserve existing character-class absorption and equivalent qualifying terminals inside supported wrappers. This task removes only automatic negative-character-class synthesis.

## API Contract

Keep `pub fn optimize(rules: Vec<Rule>) -> Vec<OptimizedRule>` as the public optimizer entry point. Preserve its vector return shape, input rule ordering, and rule names and types. The representation change is observable through each returned rule’s `expr` field; it is not an alternate mode or a new API.

Retain both public enum variants with their existing payload types:

- `OptimizedExpr::CharClass(Vec<(String, String)>)`
- `OptimizedExpr::NegCharClass(Vec<(String, String)>)`

Public consumers must remain able to construct and pattern-match both variants and recover their supplied range payloads. Removing automatic synthesis does not remove support for the public negative-class representation itself. Existing expression traversal and display APIs remain within their current semantic boundaries; no new formatting, storage-identity, annotation, malformed-input, or exact-error-message guarantee is introduced.
