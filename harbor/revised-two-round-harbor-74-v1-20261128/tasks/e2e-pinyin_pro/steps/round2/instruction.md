## Task Description
Complete the second phase of the TypeScript Chinese pinyin library in the current project. The first phase intentionally omitted the original `toneSandhi` option and contextual tone changes for 一 and 不. Implement that deferred functionality now. Independently, retire the result-producing behavior of `polyphonic(text, options?)` while preserving its public import boundary.

Conversion remains centered on `pinyin`. This change does not retire single-character multiple-reading conversion through `pinyin`, matching, syllable analysis, surname handling, dictionary extension or segmentation.

Update the production TypeScript source. Keep the supplied `lib/data/` dictionaries unchanged. Preserve `lib/index.ts` as the public entry point and the existing `@/*` → `lib/*` module-resolution convention. The environment runs TypeScript directly without a build step; do not download or install dependencies. Do not modify the supplied tests, test harness, dependencies or build configuration.

## Requirement Changes
Implement the deferred original tone-sandhi functionality in `pinyin`:

- Add the boolean `toneSandhi` option, defaulting to `true`. Explicit `true` enables the same behavior as the default.
- With sandhi enabled, 不 takes second tone before a fourth-tone syllable and otherwise retains fourth tone.
- 一 takes second tone before a fourth-tone syllable and fourth tone before a first-, second- or third-tone syllable.
- Between a reduplicated verb, both 一 and 不 take neutral tone.
- Determine the following syllable's tone from its contextually selected reading, including phrase disambiguation, rather than its isolated-character dictionary default.
- With `toneSandhi: false`, preserve the base dictionary tones instead of applying these changes.
- Apply the existing output-formatting and return-shape options to the selected readings normally.

Retire `polyphonic` under the following contract:

- Keep it as a callable named export from `lib/index.ts`. Importing the library must not itself raise the retirement error.
- Every invocation must synchronously throw a JavaScript `Error` whose message is exactly `polyphonic() has been retired`.
- Do not return an enumeration result or the former empty/non-string fallback. Validation and empty-input handling must not return before the retirement rejection.
- The rejection applies with omitted or explicit options, across all former formats, projections and filters. This includes default per-character enumeration, nested arrays, full-detail objects, tone-number projection, tone-free output and its de-duplication, numeric-tone serialization, and non-Chinese filtering.
- It also applies to Chinese text, non-Chinese text, mixed text, empty strings and non-string runtime inputs.

Do not introduce a replacement enumeration endpoint. The retirement is limited to `polyphonic`; shared implementation helpers must not extend it to other public APIs.

## Features to Preserve
Preserve every other original library requirement. The only behavior removed in this phase is the former result-producing `polyphonic` behavior; the deferred tone-sandhi requirements become active again in this phase.

In particular, preserve:

- Ordinary `pinyin` conversion, its default space-separated output, and the existing `toneType`, `pattern`, `type`, `v` and `nonZh` options.
- Single-character multiple-reading conversion through `pinyin(text, { multiple: true })`, returning all readings of that character. This is not a replacement multi-character enumeration API.
- Segmentation-based contextual reading selection, surname handling and the existing segmentation algorithms and output formats.
- `match` behavior, including non-continuous assignments, its existing precision and other options, successful source-index results, and `null` for an unmatched query. Source indices remain zero-based UTF-16 code-unit offsets, including the existing handling of surrogate-pair characters.
- The syllable-analysis helpers, including initial/final analysis, final-part analysis and tone-number extraction. They must remain usable independently of the retired endpoint; a neutral syllable's tone number remains the string `0`.
- The distinction between `pinyin`'s non-Chinese handling modes: `removed` drops non-Chinese characters, `consecutive` retains consecutive non-Chinese runs, and `spaced` separates their characters.
- Dictionary extension and all remaining original public API behavior.

Calls to these preserved APIs must not be replaced by the `polyphonic` retirement exception.

## API Contract
The public entry point remains `lib/index.ts`. Preserve the original named exports: `pinyin`, `match`, `segment`, `OutputFormat`, `polyphonic`, `addDict`, `getInitialAndFinal`, `getFinalParts` and `getNumOfTone`, together with other existing exports unaffected by this change.

`pinyin(text, options?)` gains the deferred `toneSandhi?: boolean` option, with default `true`. Enabled calls apply the contextual 一/不 rules above; disabled calls retain base dictionary tones. Existing formatting and return-shape options continue to operate on the resulting readings. No new error behavior is introduced for `pinyin`.

`polyphonic(text, options?)` remains importable and callable but no longer produces results. Invocation synchronously throws an `Error` with the exact message `polyphonic() has been retired`, regardless of the former input or option boundary. No new exception class is required. Non-string runtime rejection does not require adding a numeric TypeScript overload.

The signatures, return conventions and error behavior of the remaining public APIs are unchanged.
