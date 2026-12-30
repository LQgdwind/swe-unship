## Task Description
Update the Go package `github.com/rivo/uniseg` from the first-round implementation. Complete the deferred East-Asian Ambiguous display-width customization and narrow `ReverseString` to a Unicode code-point-order utility. These are separate changes: width customization must work throughout the existing width APIs, while only reversal loses its grapheme-cluster-preserving behavior.

Keep the library usable for Unicode segmentation, line breaking, grapheme iteration, counting, and monospace measurement. Retain the pure-standard-library implementation and the supplied Unicode 15.0.0 property tables and lookup layer.

## Requirement Changes
The first-round implementation exposes the package-level integer `EastAsianAmbiguousWidth`, initially `1`, but measures East-Asian Ambiguous characters using a fixed width of one. Implement the deferred customization now: where the existing width rules reach the East-Asian Ambiguous case, use the variable's current integer value. Its default remains `1`.

This setting must affect `StringWidth`, `FirstGraphemeCluster`, `FirstGraphemeClusterInString`, the width packed into `Step` and `StepString`, and widths exposed through `Graphemes`. Subsequent width calculations must observe changed settings, including the next cluster extracted while continuing a scan. Changing the setting affects width, not cluster contents, byte positions, remainder strings or slices, or word, sentence, and line-boundary decisions. Preserve width-rule precedence and cluster accumulation; Ambiguous classification must not override an earlier rule.

Replace grapheme-aware reversal with exact code-point reversal. For valid UTF-8, `ReverseString` returns every input code-point occurrence in reverse order across the entire string. Reverse code points, not UTF-8 bytes. Do not normalize, compose, decompose, replace, or discard characters. Constituents of multi-code-point grapheme clusters participate individually in this global reversal; grapheme boundaries no longer define the reversal unit.

Empty input still returns an empty string, and ordinary ASCII reversal remains unchanged. Control characters also participate individually, without special treatment for compound newline sequences. Unicode inputs whose code-point and grapheme reversals agree retain their results. Valid UTF-8 must not be rejected merely because reversal separates a user-perceived character. Keep the existing function rather than introducing an error result, options, or alternate reversal modes. Malformed UTF-8 is outside this changed contract; no rejection or replacement policy is prescribed for it.

## Features to Preserve
Retain Unicode 15.0.0 default grapheme, word, and sentence segmentation under UAX #29. The reversal change must not alter grapheme segmentation elsewhere, including attachment of nonspacing and spacing marks, Prepend characters, CRLF atomicity, Hangul jamo composition boundaries, regional-indicator pairing, and extended-pictographic ZWJ joining.

`Graphemes` continues iterating in original input order and exposing each current cluster's contents, byte interval, boundary information, and width. Preserve `Next`, `Runes`, `Str`, `Bytes`, `Positions`, `Reset`, `IsWordBoundary`, `IsSentenceBoundary`, `LineBreak`, and `Width`, including existing before-iteration and end-of-iteration behavior. `GraphemeClusterCount` continues counting grapheme clusters, not code points. Both first-grapheme extractors retain their cluster contents, progress, continuation, and complete-input-consumption behavior.

Preserve the existing single-code-point width checks in this order:
- Control, CR, LF, Extend, and ZWJ grapheme properties have width zero.
- Regional Indicators have width two.
- Extended Pictographic characters have width two when Emoji Presentation is Yes, otherwise one.
- U+2E3A has width three; U+2E3B has width four.
- East-Asian Fullwidth and Wide characters have width two; Ambiguous characters use `EastAsianAmbiguousWidth`; all others have width one.

Preserve cluster-based measurement. A cluster starts with the width of its first code point. For a cluster starting with Extended Pictographic, subsequent Variation Selector-15 sets its width to one and Variation Selector-16 sets it to two; other subsequent code points do not add width. These overrides do not apply to non-pictographic initial characters. For clusters starting with Regional Indicator or Hangul L, subsequent code points add no width. Otherwise their individual widths accumulate. `StringWidth` sums cluster widths.

Keep both byte-slice and string word, sentence, and line-segmentation APIs. Preserve UAX #14 line breaking with the existing Section 8.2, Example 7 numeric tailoring: Regex-Number replaces LB25 together with the accompanying `[^NU]`-qualified LB13. Final line segments retain mandatory-break behavior. Both trailing-line-break helpers remain false for empty input and otherwise inspect the final code point's BK, CR, LF, or NL class, not an earlier newline.

Keep unified iteration consistent with the specialized APIs: grapheme sequences and widths agree, and word and sentence flags report the corresponding boundaries at grapheme boundaries. Specialized line boundaries inside a grapheme need not become unified-iterator boundaries.

## API Contract
All public names and signatures remain available in `package uniseg`:
- `func ReverseString(s string) string` returns the reversed code-point sequence for valid UTF-8, with no error result.
- `EastAsianAmbiguousWidth` remains an exported, mutable `int`, defaulting to `1`. `func StringWidth(s string) int` returns total monospace-cell width using the restored customization.
- `func NewGraphemes(str string) *Graphemes` retains its existing iterator methods and types. Call `Next` before reading a cluster; it succeeds once per cluster and returns false when none remain. `Positions` uses byte offsets in the original string.
- `func FirstGraphemeCluster(b []byte, state int) (cluster, rest []byte, width, newState int)` and `func FirstGraphemeClusterInString(str string, state int) (cluster, rest string, width, newState int)` retain their result shapes. Empty input returns zero values.
- `Step` and `StepString` retain their byte-slice and string input/output forms and return the next cluster, remainder, packed `boundaries`, and new state. `MaskLine = 3`, `MaskWord = 4`, `MaskSentence = 8`, and `ShiftWidth = 4` retain their meanings: the low bits describe boundaries, and `boundaries >> ShiftWidth` gives cluster width. `LineDontBreak`, `LineCanBreak`, and `LineMustBreak` remain zero, one, and two respectively.

For stateful extractors and unified iteration, start with state `-1`, then pass that entry point's returned remainder and state to continue. States remain opaque; an empty remainder means complete consumption. All other public APIs retain their existing types and semantic boundaries. This task adds no nil-receiver, backing-storage, allocation, numerical-state, or private-helper compatibility guarantees.
