## Task Description

Update the existing `dateparse` Go package with two distinct changes: implement the standalone all-digit date and epoch formats deferred from round one, and retire acceptance of space-separated leading weekday abbreviations in default calls to `ParseAny` and `ParseFormat`.

The weekday change prevents these calls from silently discarding weekday metadata and parsing the remaining date. Callers can omit the prefix or use a supported comma-delimited RFC form instead.

Keep this a focused update to the format-detecting parser. Retain package name and module path `dateparse`, use only the Go standard library, and keep `go build ./...` working in the offline environment. Preserve existing parsing and layout behavior outside the changes described below.

## Requirement Changes

**Implement the deferred all-digit formats.** Round one omitted standalone all-digit classification by width. Implement that original functionality now:

| Input width | Interpretation | Successful `ParseFormat` result |
| --- | --- | --- |
| 4 digits | Year only, beginning January 1 at midnight | `2006` |
| 8 digits | Compact calendar date, `YYYYMMDD` | `20060102` |
| 14 digits | Compact date/time, `YYYYMMDDhhmmss`, using a 24-hour clock | `20060102150405` |
| 10 digits | Unix epoch seconds | The input string unchanged |
| 13 digits | Unix epoch milliseconds | The input string unchanged |
| 16 digits | Unix epoch microseconds | The input string unchanged |
| 19 digits | Unix epoch nanoseconds | The input string unchanged |

Parsing must return the corresponding calendar time or exact Unix instant, preserving the existing timezone and location semantics of each public API. Restore this functionality through `ParseAny`, `ParseFormat`, `ParseIn`, `ParseLocal`, `ParseStrict`, and `MustParse`, including calls using the existing parser options where applicable.

Epoch conversion must preserve the precision of the classified scale. Valid millisecond and microsecond counts must produce the correct instant even when their total nanoseconds would exceed signed 64-bit range. Support all 19-digit decimal nanosecond counts, including counts above the maximum signed 64-bit integer, without overflow or loss of nanosecond precision. For these epoch formats, `ParseFormat` must still return the original input unchanged.

This restoration does not introduce new rejection rules for other inputs or change existing invalid-calendar-date behavior.

**Retire default acceptance of space-separated weekday prefixes.** For calls to `ParseAny` and `ParseFormat` with no `ParserOption` arguments, reject any input that begins with a three-letter English weekday abbreviation immediately followed by an ASCII space. The abbreviations are `Mon`, `Tue`, `Wed`, `Thu`, `Fri`, `Sat`, and `Sun`, matched case-insensitively. The rule applies whether one or multiple ASCII spaces follow the abbreviation.

Both APIs must return a non-nil error for such an input, even when the remainder would otherwise be a supported date. Successfully parsing after removing the prefix is no longer acceptable. This includes affected ANSIC, UnixDate, RubyDate, glibc-style, combined zone-and-offset, and JavaScript-style forms. A numeric offset, named zone, or parenthesized zone description later in the input does not exempt it from the rule.

Keep both APIs operational as genuine parsing and layout-detection functions. Panics, missing symbols, build failures, or blanket rejection of supported inputs do not satisfy this change. Error wording and the accompanying time or layout value are unspecified when an error is returned.

The retirement boundary is limited to these two APIs called without options. It does not establish an additional weekday-rejection requirement for option-bearing calls or for `ParseIn`, `ParseLocal`, `ParseStrict`, and `MustParse` merely because they share parsing helpers.

## Features to Preserve

Preserve existing behavior outside the restored all-digit formats and the specified default-call retirement boundary. In particular:

- **Comma-delimited weekdays remain supported.** A weekday immediately followed by a comma is outside the new rejection rule. Retain supported RFC-style parsing and layouts, including named zones, numeric offsets, single-digit time fields, and the literal `Mon,` layout prefix.
- **Month-name dates without the retired prefix remain supported.** Preserve month-first and day-first forms, abbreviated and fully spelled month names, case-insensitive month recognition, and existing punctuation, padding, and layout-token choices. Do not disable month-name parsing to implement the weekday change.
- **ISO and numeric-offset parsing remain supported.** Preserve date-only and date/time forms, fractional seconds, and correct interpretation of offsets with or without a colon.
- **Slash-date interpretation and options remain intact.** Keep month-first interpretation by default. `PreferMonthFirst(false)` selects day-first interpretation and its corresponding layout. Preserve `RetryAmbiguousDateWithSwap(true)` recovery when swapping month and day makes the date valid, and preserve errors when retry is disabled and the selected interpretation is invalid.
- **Location handling remains intact, including during retry.** Zone-less `ParseAny` calls use UTC, `ParseIn` uses the supplied location, and `ParseLocal` uses `time.Local`. These distinctions must remain correct when the process-local timezone is not UTC. Retrying an ambiguous date must retain the calling API's location semantics. Unix epoch values denote absolute instants rather than location-dependent calendar times.
- **Strict and must-parse behavior remain intact.** `ParseStrict` continues to reject ambiguous slash dates with `ErrAmbiguousMMDD`. `MustParse` returns a time on success and panics on parse failure.
- **Existing leading-whitespace rejection remains intact.** Do not add trimming that turns previously rejected leading-space inputs into successful parses.

Other supported formats, layout-detection rules, options, and invalid-input behavior remain unchanged.

## API Contract

Retain the existing opaque `ParserOption` type and these public signatures:

- `func ParseAny(datestr string, opts ...ParserOption) (time.Time, error)`
- `func ParseIn(datestr string, loc *time.Location, opts ...ParserOption) (time.Time, error)`
- `func ParseLocal(datestr string, opts ...ParserOption) (time.Time, error)`
- `func ParseStrict(datestr string, opts ...ParserOption) (time.Time, error)`
- `func MustParse(datestr string, opts ...ParserOption) time.Time`
- `func ParseFormat(datestr string, opts ...ParserOption) (string, error)`
- `func PreferMonthFirst(preferMonthFirst bool) ParserOption`
- `func RetryAmbiguousDateWithSwap(retryAmbiguousDateWithSwap bool) ParserOption`

Keep the exported sentinel `ErrAmbiguousMMDD`.

For successful inputs, parsing APIs return the detected time and `ParseFormat` returns the detected Go reference-time layout, except that the restored epoch formats return their input string unchanged as specified above. Supported successful inputs must not become errors merely to enforce the weekday retirement.

For inputs inside the default-call weekday boundary, both `ParseAny` and `ParseFormat` must return a non-nil error. A weekday immediately followed by a comma does not fall inside that boundary. No exact error message or result value alongside the error is required.
