## Task Description

Make Dubbo’s SSE publishing encoder payload-only and add an explicit, byte-budgeted batch publishing operation. Applications must retain ordinary SSE data streaming, including multiline payloads and caller-supplied character encodings, but must no longer publish structured event envelopes through `ServerSentEventEncoder`.

The affected production APIs are in `org.apache.dubbo.remoting.http12.message`, within the `dubbo-remoting/dubbo-remoting-http12` module. Limit this work to retiring structured-envelope encoding and adding bounded batching. The `ServerSentEvent` model remains available independently of whether the encoder accepts it.

## Requirement Changes

At `ServerSentEventEncoder.encode(OutputStream outputStream, Object data, Charset charset)`, reject every `ServerSentEvent` instance with `org.apache.dubbo.remoting.http12.exception.EncodeException` and the exact message `Structured SSE envelopes are no longer supported`.

Rejection must happen before any invocation of the configured payload encoder and before any attempt to write to the caller’s output stream. Previously written output must remain unchanged. Do not serialize the envelope as an ordinary payload, unwrap its contained data, or emit an event terminator for the rejected input. This removes structured-envelope publishing as a whole, regardless of which fields are populated or whether the envelope is empty.

Preserve the adjacent single-payload behavior:

- Supported non-envelope payloads continue to use the configured `HttpMessageEncoder`. It receives the identical original payload object and the supplied charset, with one payload-serialization invocation per successful single encoding.
- Multiline serialized payload text retains SSE data framing: each data line has the `data:` prefix with no inserted space, each field line ends with LF, and the event ends with the additional LF that separates events.
- The supplied charset continues to control both payload serialization and final framed output bytes. Non-ASCII content remains supported with UTF-8 and UTF-16LE; framing must use the requested charset as well.
- `contentType()` and `mediaType()` continue to return the configured delegate’s values, preserving the media-type object identity. `supports(String mediaType)` forwards the requested string and returns the delegate’s boolean result for both supported and unsupported queries.

Do not change unrelated existing APIs or their established semantic boundaries, including cluster configuration and sticky-invoker selection. This task does not introduce HTTP Content-Type parsing changes, a default charset, or new single-encoding null-input rules. Retain the repository’s existing Java formatting requirements.

## New Requirements

Add `public byte[] encodeBatch(Iterable<?> payloads, Charset charset, int maxEncodedBytes)` to `ServerSentEventEncoder`.

For supported, non-null raw payloads, return the byte-for-byte concatenation of their individual single-payload encoding outputs in iterable order. Add no separators beyond those already present in each encoded event. Accept `Iterable<?>` inputs without requiring a collection-specific interface. Generic payload objects must reach the configured serializer by identity and in order, using the supplied charset; batching must not replace them with string representations. Multiline framing and non-ASCII charset behavior must remain consistent with individual encoding, including UTF-8 and UTF-16LE.

Enforce `maxEncodedBytes` against the complete encoded byte length, including data prefixes, line endings, and event terminators. Character counts are not byte budgets: multibyte content and framing encoded in the requested charset contribute their actual byte lengths. A result exactly equal to the budget succeeds. Exceeding the budget throws `IllegalArgumentException`; do not truncate an event or return a partial batch. A negative budget also throws `IllegalArgumentException`. An empty iterable with a zero budget returns an empty byte array.

Reject a null iterable, null charset, or null entry with `NullPointerException`. A null charset is invalid even when the iterable is empty and the budget is zero.

Structured batch entries have the same rejection type and exact message as structured inputs to single encoding. Neither the envelope nor its contained payload may be passed to the payload serializer. A structured entry remains an error when it follows valid raw entries.

If the payload serializer throws `EncodeException`, the batch invocation must fail with `EncodeException` rather than successfully returning the preceding entries. All batch failures return no partial byte array. There is no requirement to roll back serializer calls already performed for preceding entries, nor to preserve exception identity or cause for serializer-thrown `EncodeException`. Batching is opt-in through the new operation; existing single-event calls must not acquire batch buffering.

## API Contract

Keep the existing `ServerSentEventEncoder(HttpMessageEncoder)` constructor and `void encode(OutputStream, Object, Charset)` entry point. Add the public batch method with exactly the parameter types and `byte[]` return type specified above. No exact error message is prescribed for budget errors.

Keep `ServerSentEvent<T>` and its existing public constructor `ServerSentEvent(String id, String event, Duration retry, String comment, T data)`, `builder()`, fluent builder methods `id`, `event`, `retry`, `comment`, `data`, and `build`, and getters `getId`, `getEvent`, `getRetry`, `getComment`, and `getData` intact. Constructor and builder round trips retain field values and the identical generic payload reference. All model fields remain nullable, an untouched builder produces null fields, and setting builder fields to null clears them for subsequent builds. Reusing or clearing a builder must not alter an event already built from it. Introduce no new model validation.

For supported raw single-payload encoding, an `IOException` while writing the final output remains wrapped in `EncodeException` with the exact message `Error encoding ServerSentEvent` and a null cause. A payload delegate that throws `EncodeException` must continue to cause single encoding to fail with `EncodeException`; this does not require converting other serializer exception types into `EncodeException`. Model preservation does not restore permission to encode model instances through either publishing operation.
