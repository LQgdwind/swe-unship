## Task Description

Retire JSON text sequence support from HTTPX's existing response JSON iterators. Keep `Response.iter_json()` and `Response.aiter_json()` available, but make `application/json-seq` an unsupported media type for both methods. Structured response iteration should continue to support ordinary JSON documents and newline-delimited JSON without changing their parsing or lifecycle behavior.

The unsupported-media-type error must occur lazily when iteration first advances. For an open streaming response, rejecting JSON-sequence iteration must leave the body unread and the response open, allowing the caller to explicitly process the raw response instead.

This is a focused removal of a supported protocol, not a replacement of the JSON iterator APIs or a redesign of other response body APIs.

## Requirement Changes

Reject `application/json-seq` with the existing public `httpx.DecodingError` exception. Media-type matching remains case-insensitive, and media-type parameters must not restore support. Rejection applies regardless of whether the body contains valid JSON-sequence data, malformed content, an empty payload, or only whitespace. A valid charset or an encoding that could otherwise be detected must not enable decoding of this media type.

Calling either JSON iterator method must still return its iterator without raising the unsupported-media-type error. The first synchronous or asynchronous advance must raise `httpx.DecodingError` without yielding a value. This applies to streaming responses and cached in-memory content. Independently obtained iterators over the same cached JSON-sequence response must each reject on first advancement, including asynchronous iterators.

For an open, unconsumed streaming response, this rejection is a media-type preflight:

- Do not request any body data or enter the underlying body iterator.
- Do not call the stream's close operation or close the response.
- Leave `response.is_closed` and `response.is_stream_consumed` false.

After synchronous rejection, the caller must be able to consume the complete original body through `Response.iter_raw()`. Normal completion of that raw iteration must close the response as usual. Do not add automatic fallback parsing, reinterpret JSON-sequence content as NDJSON, or convert it to another format.

The entire JSON-sequence decoding capability is retired. Its former framing, record handling, encoding detection, successful exhaustion, replay, and successful JSON-stream completion behavior are no longer supported. This does not remove raw access to response bytes.

## Features to Preserve

Preserve ordinary JSON document iteration for `application/json` and `application/*+json`, and NDJSON iteration for both `application/ndjson` and `application/x-ndjson`. Admission remains case-insensitive and permits media-type parameters. Missing or unsupported Content-Type values must continue to raise `httpx.DecodingError`; the `+json` suffix only qualifies media types in the `application/` tree.

For ordinary JSON documents, preserve these semantics:

- Parse exactly one JSON text, allowing leading whitespace and an optional leading BOM.
- Yield an object or scalar once. Expand a top-level array into its elements in order, retaining nested arrays as individual values. An empty top-level array yields no values.
- Permit only whitespace after the complete document. Empty or whitespace-only content, malformed or incomplete JSON, invalid delimiters, trailing commas, and trailing non-whitespace data remain decoding errors.
- Do not permit a BOM inside a top-level array in place of an element.

For NDJSON, retain LF, CR, and CRLF line separation and ignore blank or whitespace-only lines. Each nonblank line must contain exactly one JSON text with only surrounding whitespace. Process a final nonblank line even without a terminating newline. A BOM is permitted only at the start of the first nonblank line, not on later records. Preserve record ordering and reconstruction across transport chunk boundaries, including asynchronous streaming.

Retain encoding handling for supported JSON documents and NDJSON. An explicit `charset` must name a valid codec; an unknown or empty charset raises `httpx.DecodingError`. Without a charset, retain JSON encoding detection for UTF-8, UTF-16, and UTF-32, including BOM handling and supported byte orders. Encoding detection and incremental decoding must continue to work when encoded content is split across stream chunks.

Preserve successful stream completion and cached-content behavior for supported formats. Completing JSON document or NDJSON iteration consumes and closes a streaming response. Subsequent JSON iteration raises `httpx.StreamConsumed`; reading an already-consumed, uncached stream retains its existing consumed-stream error behavior. In-memory JSON and NDJSON content remains repeatably iterable. Malformed supported JSON encountered during streaming must continue to raise `httpx.DecodingError` and close the response, including asynchronous document failures and synchronous NDJSON failures.

## API Contract

Keep the existing no-argument public interfaces and their return protocols:

- `Response.iter_json(self) -> Iterator[JSONValue]` returns a synchronous iterator of parsed JSON values.
- `Response.aiter_json(self) -> AsyncIterator[JSONValue]` returns an asynchronous iterator of parsed JSON values, not an awaitable containing a collection.

For `application/json-seq`, both interfaces raise `httpx.DecodingError` on first advancement rather than producing a value or successfully exhausting. No new exception class or exact error-message requirement is introduced.

Retain `Response.iter_raw(self, chunk_size=None)` as the existing synchronous raw-byte iterator, including its default chunk-size behavior and normal completion closure. JSON-sequence preflight rejection must not cause a previously open, unconsumed response to raise `StreamConsumed` when this raw iterator is subsequently used.

Keep existing response body APIs and their semantic boundaries unchanged outside this removal, including `Response.json()`, byte and text access, and explicit closing. The contract concerns public behavior; it does not require particular private parser classes, helper layouts, import aliases, or exact type annotations.
