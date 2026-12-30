## Task Description

Update the `xknx` codec library in two areas: implement the DPT 9 numeric conversion deferred from round one, and retire support for partial calendar-and-clock timestamps in DPT 19.001.

Timestamp consumers need a complete calendar date and clock time rather than a partially valid timestamp. This is an intentional compatibility break for `DPTDateTime`: timestamps declaring their year, calendar date, or clock time unavailable must no longer successfully encode or decode. Weekday and working-day information remain optional metadata.

Keep the existing codec classes, public imports, payload wrappers, and exception classes. The relevant implementations are `xknx/dpt/dpt_9.py` and `xknx/dpt/dpt_19.py`. Do not remove the separate time-only or date-only codecs or introduce a replacement timestamp API.

## Requirement Changes

**Implement the deferred DPT 9 conversion.** Round one retained the public DPT 9 classes and registry metadata but omitted their numeric encoding and decoding. Implement this original requirement now for `DPT2ByteFloat` and its subclasses, including `DPTTemperature`.

- Use the two-byte KNX floating-point format: a sign bit, a four-bit exponent, and an eleven-bit mantissa with signed interpretation. The represented value is `0.01 * mantissa * 2**exponent`.
- Support signed values, exponent scaling, and the generic codec's full representable range, from `-671088.64` through `670760.96`. The generic codec must not inherit the temperature-specific range restriction.
- Restore inherited conversion for `DPTTemperature`, enforcing its existing temperature limits on both encoding and decoding. Out-of-range values must be rejected rather than silently saturated to a boundary.
- Valid numeric values and coercible numeric strings must convert successfully, subject to the codec's range and wire precision. Preserve the original rounding and near-zero behavior.
- Invalid encoding inputs must raise `xknx.exceptions.ConversionError`. This includes failed numeric coercions, non-finite values, and values outside the applicable range; do not leak numeric coercion exceptions.
- A DPT 9 payload with the wrong length must raise the existing `CouldNotParseTelegram` exception.

This numeric conversion requirement is independent of the DPT 19 compatibility change below.

**Retire partial DPT 19 timestamp conversion.** At the mapping-input boundary, replace successful encoding of the following incomplete timestamp states with `ConversionError`:

- The year is omitted from an otherwise complete timestamp.
- Both `month` and `day` are omitted while the year and clock remain supplied.
- All three clock fields—`hour`, `minutes`, and `seconds`—are omitted while the calendar date remains supplied.

These states must no longer produce payloads representing an unavailable year, calendar date, or clock time.

At the payload-input boundary, reject an otherwise correctly sized DPT 19 payload with `ConversionError` whenever its status byte has any of these bits set:

- `year_invalid`, mask `0x10`.
- `date_invalid`, mask `0x08`.
- `time_invalid`, mask `0x02`.

Rejection depends on the status bits, not on whether the associated data bytes happen to contain plausible values. Do not return a partially valid decoded timestamp for these payloads.

This change does not retire `day_of_week_invalid` (`0x04`) or `working_day_invalid` (`0x20`). Those bits must continue to express unavailable optional metadata.

## Features to Preserve

- Complete DPT 19 timestamps must retain their existing eight-byte wire format, including year offset, calendar fields, weekday/hour packing, clock fields, and status bits.
- Preserve the meanings and encoding of `fault`, `working_day`, `dst`, `external_sync`, and `source_reliable`.
- Omitting `day_of_week` must remain valid for a complete calendar-and-clock timestamp. Encoding must retain its existing invalid-weekday representation, and decoding must return `day_of_week=None` without losing the calendar or clock fields.
- Omitting `working_day` must likewise remain valid. Preserve its invalid-working-day representation and decode it as `working_day=None` while retaining the timestamp and other metadata.
- A DPT 19 payload whose length is not eight bytes must still raise `CouldNotParseTelegram`, including when its bytes also contain one of the retired validity masks. Preserve this malformed-length distinction from correctly sized but unsupported timestamps.
- Keep `DPTTime` and `DPTDate` working independently, with their existing accepted inputs, wire formats, and decoded object attributes.
- Preserve public DPT 9 classes, subclass metadata, imports, and transcoder registration while supplying their deferred conversion implementation.
- Preserve all other original codec requirements and behavior not changed above. Do not broaden this timestamp retirement into additional removal boundaries or unrelated validation changes.

## API Contract

All affected codec classes remain importable through `xknx.dpt`; exceptions remain available through `xknx.exceptions`.

- `DPT2ByteFloat.to_knx(value)` and inherited subclass encoders return a two-byte `DPTArray` for valid numeric inputs. Invalid or out-of-range encoding inputs raise `ConversionError`.
- `DPT2ByteFloat.from_knx(payload)` and inherited subclass decoders return the decoded floating-point value. Enforce the applicable subclass range and retain `CouldNotParseTelegram` for wrong-length payloads.
- `DPTDateTime.to_knx(mapping)` retains its existing mapping-based interface and returns an eight-byte `DPTArray` for supported complete timestamps. The mapping keys remain `year`, `month`, `day`, `hour`, `minutes`, `seconds`, `day_of_week`, `fault`, `working_day`, `dst`, `external_sync`, and `source_reliable`. The incomplete timestamp states listed above raise `ConversionError` instead of returning a payload.
- `DPTDateTime.from_knx(payload)` retains its existing decoded-object interface, exposing calendar fields, clock fields, weekday metadata, and status attributes. For correctly sized supported payloads, unavailable optional weekday and working-day metadata remain `None`. A set year-, date-, or time-invalid bit raises `ConversionError`; an incorrect payload length raises `CouldNotParseTelegram`.

Do not change callers to a new API, replace the payload wrappers, or introduce new exception types for these changes.
