## Task Description

Update logx structured JSON logging so fields retain machine-readable native values rather than being silently replaced with display strings. Add support for typed `log/slog.Value` values, recursive groups, and `Any` payloads through the existing structured logging APIs.

Confine production changes to `core/logx/writer.go`. Preserve public signatures and keep this change limited to structured JSON fields. Do not introduce a general slog handler, change plain-text field presentation or message-content processing, or broaden unrelated logging behavior.

## Requirement Changes

After the existing outer `Sensitive` masking step, ordinary structured JSON field values must follow `encoding/json` semantics. The logger must not invoke `Error()` or `String()` merely to obtain a JSON field representation. This applies to both nonnil and typed-nil receivers.

- Scalar errors and `fmt.Stringer` values use their native JSON representations rather than their presentation text. Elements of `[]error` and `[]fmt.Stringer` likewise encode natively.
- Scalar `time.Duration` values and elements of `[]time.Duration` encode as integer nanoseconds, not human-readable strings.
- Elements of `[]time.Time` use native time JSON marshaling rather than display formatting. Scalar `time.Time` retains its existing native JSON marshaling.
- Nil `[]error`, `[]time.Duration`, `[]time.Time`, and `[]fmt.Stringer` slices encode as null. Nonnil empty slices encode as empty arrays.
- Collections preserve element order. Typed-nil error and Stringer elements encode as null, while nonnil elements retain their native representations. Standalone typed-nil error and Stringer fields also encode as null without presentation calls.

Explicit `json.Marshaler` implementations remain authoritative within the native JSON pipeline. A value implementing both Marshaler and Stringer uses its explicit JSON representation without a logger-initiated `String()` call. The restriction on presentation calls does not constrain behavior implemented internally by a user-supplied `MarshalJSON` method.

Preserve the existing plain-text conversion boundary for scalar and collection forms of errors, durations, times, and Stringers, including the existing presentation safety helpers and their nil and panic handling. The JSON-only change must not replace or redefine those helpers’ behavior.

Keep field merging unchanged in JSON and plain encodings, including direct writer use. Later local fields overwrite earlier local fields; local fields override same-key global fields; unrelated global fields remain present. Plain output must not render superseded duplicate keys. Preserve ordinary primitive JSON representations and the existing choice between JSON and plain encoding.

## New Requirements

Support `log/slog.Value` as a structured JSON field value without adding a public adapter or changing how callers construct fields. Extract supported contained values into their corresponding native representations:

- Strings become JSON strings, and booleans become JSON booleans.
- `int64` and `uint64` become JSON integers. Preserve signed and unsigned values exactly, including values beyond the exact-integer range of `float64`; normalization must not introduce floating-point precision loss.
- Finite `float64` values become JSON numbers.
- Duration values become integer nanoseconds.
- Time values use native `time.Time` JSON marshaling.

Recursively expand slog groups into JSON objects with typed leaves. Within each group, later attributes with the same key overwrite earlier attributes. Empty groups encode as empty objects, not null or presentation strings. Nested groups retain their object structure.

Unwrap slog `Any` payloads into the native JSON field pipeline. Structured payloads remain structured, including payloads implementing Stringer without an overriding JSON marshaler. Unwrapping must not introduce logger-initiated presentation calls.

A `Sensitive` payload newly exposed through `Any` receives one masking step, including when exposed inside nested groups. Its returned representation must not be masked again merely because it also implements `Sensitive`. Returned explicit JSON marshalers retain control of their representation. Supported slog values returned by an outer field mask must also be normalized without repeating that masking step.

The contained-string output of `slog.StringValue` remains supported. This addition is limited to the stated `slog.Value` kinds; it does not establish new behavior for nonfinite floats, additional slog kinds, general slog integration, or plain-text slog normalization.

## API Contract

Retain `NewWriter(w io.Writer) Writer`, `Field(key string, value any) LogField`, the existing `LogField` structure, and all existing `Writer` method signatures. Methods accepting `...LogField` continue to accept those fields. Introduce no new public normalization return value or returned-error channel. Existing JSON serialization and writer-error reporting remain unchanged.

The outer field path masks a `Sensitive` input once before processing its representation. Continuing normalization must not remask the returned value merely because it also implements `Sensitive`, whether that result is an ordinary object or an explicit JSON marshaler. Masking newly exposed slog `Any` payloads is a separate boundary; this does not require recursively masking arbitrary members of native objects.

Message content remains outside the field-normalization change. Non-string error and Stringer messages retain native JSON encoding in JSON mode without logger-initiated presentation calls, and explicit message marshalers retain their JSON representation. Plain-text error and Stringer messages retain presentation handling; a dual Marshaler/Stringer message uses Stringer presentation in plain mode. Ordinary accompanying fields remain present. Direct `Sensitive` messages retain their masked representation with one masking invocation per emission in either encoding. String-message truncation remains unchanged.

Retain log-level filtering, enabled log emission, context-carried fields, and their availability across repeated logging calls. Removing JSON field presentation calls must not remove these capabilities. Existing APIs outside the expressly changed field boundary retain their existing semantic scope.
