## Task Description
Restore the original strict ISO 8601 parsing functionality deferred from round one. Independently, retire weekday-targeted arithmetic from `dateutil.relativedelta.relativedelta`. Calendar-component adjustments remain supported, while weekday scheduling remains available through recurrence rules.

## Requirement Changes
Implement the deferred `dateutil.parser.isoparse` function and `isoparser` class. Round one required only importable names for these APIs, not callable placeholders or parsing implementations. Round two requires their original functionality:

- Parse extended and basic calendar dates, ISO week dates, ordinal dates, and reduced-precision dates.
- Support extended and basic times, fractional seconds, end-of-day midnight rollover, UTC designators, and signed numeric timezone offsets.
- Accept both text and bytes and preserve the original validation behavior.
- Support the configurable date/time separator and the class methods `isoparse`, `parse_isodate`, `parse_isotime`, and `parse_tzstr`.

Separately, keyword-mode `relativedelta` construction with a non-None weekday object must raise `ValueError` during construction, before date arithmetic. This retirement includes unqualified selectors, positive and negative ordinal selectors, inclusive matches, and selectors combined with relative components or absolute replacements. It applies to weekday objects exported through either `dateutil.relativedelta` or `dateutil.rrule`. No exact exception message is required.

Integer weekday inputs, mutation of an existing delta's attributes, reflection signatures, and combinations of diff-mode inputs with weekday selectors are outside this change. Do not broaden the retirement to these cases.

## Features to Preserve
Preserve ordinary `relativedelta` behavior without weekday selection: plural-component addition, singular-component replacement, month-end and leap-year clamping, date and datetime arithmetic, scalar and delta operators, negation, component-wise absolute values, equality, truth values, and the weeks-to-days relationship. Preserve diff-mode signed differences and round trips. Both omission of `weekday` and explicit `weekday=None` remain supported.

Keep weekday exports and recurrence scheduling working, including ordinal weekday rules and use of the exported weekday objects with recurrence APIs.

Preserve timezone offsets and transition behavior, including POSIX weekday rules, default DST transitions, Julian and ordinal transition rules, and zones without DST. Timezone construction and transition calculations must continue to work despite the public constructor retirement; their internal rule representation is not prescribed.

Do not change the generic natural-language parser, other timezone APIs, Easter computation, utilities, or the original offline installation requirements. All original requirements not explicitly deferred or retired remain binding. The ISO names remain importable in both phases.

## API Contract
Restore functional strict ISO parsing under the original public import paths:

- `dateutil.parser.isoparse(dt_str)` returns a `datetime.datetime`.
- `dateutil.parser.isoparser(sep=None)` provides configurable separator handling and an `isoparse` method returning a `datetime.datetime`.
- `parse_isodate` returns a `datetime.date`.
- `parse_isotime` returns a `datetime.time`, with timezone information when the input contains a UTC offset.
- `parse_tzstr` returns a timezone object.

Keep the other public package exports unchanged. Retire only weekday-object selection in keyword-mode `relativedelta` construction, rejecting it immediately with `ValueError`; do not retire recurrence scheduling or ordinary component-based delta operations.
