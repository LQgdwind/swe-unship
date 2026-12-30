## Task Description

Retire complete-calendar document ingestion from the recurrence parsing APIs in `src/dateutil/rrule.py`, while preserving recurrence-fragment parsing, timezone interoperability, and calendar export.

Recurrence evaluation should not implicitly select an event from a calendar document or interpret its embedded timezone definitions. Applications importing calendar documents must extract and validate recurrence fragments through a separate calendar-import layer. This task does not add a replacement importer.

Keep `rrulestr` and `rruleset.from_str` available for recurrence fragments. Keep `rrule.to_ical()` and `rruleset.to_ical()` available as calendar-document producers. Calendar export becomes an output-only boundary for these recurrence APIs: exporting a document remains supported, but feeding that complete document back into either recurrence input API is no longer supported.

## Requirement Changes

Both public parsing entry points must reject a string whose first non-whitespace content line is `BEGIN:VCALENDAR`, matched case-insensitively. Leading whitespace must not bypass rejection. The boundary applies with either LF or CRLF line separators.

Raise `ValueError` during the public parsing call, rather than returning a rule, a set, or a partially extracted recurrence. No exact exception message is required for this rejection. The same behavior applies when `forceset=True` is requested.

Complete-document rejection is independent of the calendar's contents. Do not salvage recurrence data from an event, select the first event, or use embedded timezone definitions to produce a result. Embedded timezone content must not cause an external `tzids` resolver to run instead of rejecting the document. Documents containing folded recurrence lines, inclusion or exclusion dates, unrelated event metadata, or multiple events remain rejected.

Documents produced by either retained `to_ical()` method are complete calendar documents and therefore fall under this rejection boundary. Successful export must not depend on successful re-import.

This removal does not change the public recurrence-fragment format or remove fragment unfolding support. It does not require private calendar-ingestion helpers, internal storage, or unused imports to remain available. Do not broaden accepted input types or add new calendar-import entry points as part of this change.

## Features to Preserve

Preserve timezone-aware recurrence-fragment serialization and parsing:

- `str(rule)` retains `DTSTART` timezone information, using `TZID` for supported non-UTC named zones and a `Z` suffix for UTC. UTC `UNTIL` values retain their `Z` suffix. Parsing the resulting fragment preserves its occurrence sequence, including the existing automatically generated timezone-aware start behavior.
- Flat `RDATE` properties retain `TZID`, `VALUE=DATE`, and `VALUE=DATE-TIME` support. Date-only values produce midnight datetime occurrences. Multiple inclusion dates and inclusion dates using a timezone different from `DTSTART` remain supported.
- External timezone resolution remains available through the default resolver, an explicit mapping, or a callable. Removing embedded calendar timezone ingestion must not remove these fragment capabilities.
- Recurrence-set fragments continue to combine inclusion rules and dates with exclusion rules and dates. Preserve chronological occurrence evaluation, exclusion precedence, and str-based round trips for naive and supported timezone-aware sets.

Preserve recurrence-set string layout: emit `DTSTART` once from the first inclusion rule when available, followed by `RRULE`, `RDATE`, `EXRULE`, and `EXDATE` groups in that order. Exclusion rules use the `EXRULE:` prefix. Non-UTC aware inclusion and exclusion dates retain `TZID`; UTC dates retain `Z` suffixes.

Preserve calendar export independently of import. Single-rule export retains its `VCALENDAR`/`VEVENT` envelope, start property, and recurrence rule. UTC starts use `Z` and do not introduce a `VTIMEZONE`. Non-UTC named-zone starts retain their timezone identifier and a `VTIMEZONE` containing a `STANDARD` component whose `TZOFFSETFROM` and `TZOFFSETTO` are derived from the UTC offset at the start datetime. This remains simplified timezone serialization, not a new guarantee of complete transition-history export.

Set export retains its calendar/event envelope and recurrence properties, including inclusion dates. Emit one `VTIMEZONE` per unique non-UTC timezone: sharing a named zone between a rule and a date must not duplicate its block, while distinct named zones retain separately identified blocks. Arbitrary fixed-offset timezone identifier spelling is not prescribed; emitted date references must consistently identify the corresponding timezone blocks. For the generated fixed-offset exclusion fixtures, explicit `VALUE=DATE-TIME` and either date-property parameter order are permitted.

Keep adjacent existing APIs unchanged: rule equality, hashing, reconstructable representations, read-only recurrence properties, and count behavior; set component tuple accessors, equality, representations, shallow copying, union, and subtraction. Preserve their existing semantic boundaries rather than redesigning them as part of the ingestion removal. Union and subtraction must preserve their original component-combination and occurrence semantics, but this task adds no allocation or operand-immutability requirement for those two operations. This clarification does not alter shallow-copy independence or any original assertion.

## API Contract

`dateutil.rrule.rrulestr(s, **kwargs)` remains the public recurrence-fragment parser. Accepted fragments continue to return an `rrule` or `rruleset` according to their contents and existing options. `forceset=True` returns an `rruleset`. The complete-calendar boundary described above instead raises `ValueError` synchronously, without returning a recurrence result.

For fragment timezone resolution, `tzids` accepts a mapping from names to timezone objects, a callable receiving a timezone name, or `None`. The default is `None`, which uses `dateutil.tz.gettz`. Existing conflicting-timezone validation remains intact: a date property specifying both a resolved `TZID` and an explicit timezone suffix raises `ValueError` with the message `date property specifies multiple timezones`.

`dateutil.rrule.rruleset.from_str(s, **kwargs)` remains a classmethod with forced-set semantics. Accepted fragments always return an `rruleset`, including a single-rule fragment supplied with an explicit `dtstart`. Fragments containing `DTSTART`, `RRULE`, and `RDATE` retain their inclusion-date occurrences. Complete-calendar strings raise `ValueError` under the same whitespace, case, and line-ending boundary as `rrulestr`.

`dateutil.rrule.rrule.to_ical()` and `dateutil.rrule.rruleset.to_ical()` retain their original multiline textual calendar-serialization obligations. Observe their actual output after text normalization without imposing a concrete Python `str` return type. Their output remains suitable for calendar export, but complete documents are not accepted by these recurrence parsing APIs. This does not broaden parser input types or introduce an additional error-message contract.
