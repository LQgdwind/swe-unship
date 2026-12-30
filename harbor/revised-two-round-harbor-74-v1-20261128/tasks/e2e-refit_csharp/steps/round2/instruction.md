## Task Description

Restore the enumerable JSON Lines request-body feature deferred from round one, and retire implicit raw-value multipart conversion in Restly’s generated REST clients.

Multipart uploads must use explicit `StreamPart`, `ByteArrayPart`, or `FileInfoPart` wrappers rather than automatic conversion of raw payloads into form-data fields. Keep supported wrapper uploads and ordinary non-multipart bodies working.

Apply the multipart change at the public generated-client boundary: annotated consumer interfaces instantiated through the `RestlyClient.For<T>` overloads accepting an `HttpClient`. Interfaces declaring the retired parameter types must remain compilable, and their clients must remain constructible. Reject the affected multipart invocation rather than failing compilation or client construction.

## Requirement Changes

Restore `[Body(BodySerializationMethod.JsonLines)]` request serialization for enumerable values. Serialize each element as a JSON document in enumeration order, separated by a single LF, with no trailing newline. Send the content as `application/x-ndjson` without a charset parameter. An empty sequence produces an empty body with that media type. Preserve normal JSON serialization behavior, including default camelCase property names, nested objects and arrays, scalar values, null elements, and escaping of quotes and embedded newlines. Embedded newlines in a JSON string must not create additional record separators. This restores request-body functionality; existing response-streaming behavior remains unchanged.

Multipart method invocation must raise `System.NotSupportedException` before invoking the `HttpClient` message handler when a part is any of the following:

- A non-null raw `byte[]`.
- A readable raw `Stream`.
- A raw `FileInfo` referring to an existing file.
- A non-null raw `string`.
- A populated, sealed JSON-serializable DTO.
- A `DateTime` or `Guid` value.
- A nonempty `IEnumerable<string>`.

Remove implicit conversion for these values rather than silently omitting them, serializing them through another multipart path, or sending a partial request. A valid upload wrapper in the same invocation does not make a forbidden raw part acceptable: the entire invocation must fail without reaching the handler. Reject `DateTime` and `Guid` independently, including when either is the only part.

The collection change removes automatic raw-text expansion. It does not remove ordered expansion of `IEnumerable<StreamPart>`. The rejection contract does not specify exception messages or additional retirement behavior for null parts, empty collections, other collection shapes, unsupported custom part classes, null collection elements, or enumeration failures.

These restrictions concern multipart part binding only. Do not apply them to ordinary non-multipart `[Body]` values or parameters serving other request bindings.

## Features to Preserve

Explicit wrapper uploads must still send `multipart/form-data`, preserving parameter order, payload contents, supplied filenames, field names, and supplied media types. A `FileInfoPart` uses its supplied upload filename, which need not match the underlying file’s basename. The documented default multipart boundary remains `----MyGreatBoundary`; equivalent quoted or unquoted boundary header parameters are acceptable.

A nonempty `IEnumerable<StreamPart>` emits one part per element in enumeration order. Elements without a wrapper-name override share the collection parameter’s field name while retaining their individual filenames, content types, and payloads. Field-name precedence remains the wrapper’s non-null `name`, then `[AliasAs]`, then the declared parameter name.

Outside multipart, a plain `[Body] string` remains verbatim text with `text/plain; charset=utf-8`. `[Body(BodySerializationMethod.Json)] string` remains a JSON-quoted string with `application/json; charset=utf-8`. Preserve ordinary JSON object bodies and URL-encoded bodies, alongside the restored JSON Lines request behavior.

Non-multipart stream bodies must continue delivering their payloads. For readable nonseekable streams of unknown length, `[Body(buffered: true)]` provides a known `Content-Length` before the body is read, whereas explicitly unbuffered and default streamed bodies leave that header absent at that point. Ordinary buffered object bodies must also retain their known-length behavior. This task adds no stream ownership or disposal guarantee.

Keep unrelated generated-client behavior unchanged within its existing supported boundaries: HTTP verbs; route escaping, optional and catch-all segments, aliases, dotted property access, prefixes and URL resolution; query flattening, formatting, collections and presence flags; headers and authorization; request options and metadata; generic and inherited interfaces; cancellation and timeouts; response return types and streaming formats; and existing HTTP, transport, deserialization, and exception-factory handling. Non-multipart workflows combining these bindings must continue to work. Successful raw multipart conversion is not part of this preservation boundary.

## API Contract

All public types remain in the `Restly` namespace. Preserve `RestlyClient.For<T>(HttpClient client)` and `RestlyClient.For<T>(HttpClient client, RestlySettings? settings)`, returning implementations of the annotated interface. Interfaces declaring the retired multipart inputs remain valid for client construction; invoking their affected methods produces `System.NotSupportedException` before any handler call. No particular exception message is required, and method return declarations remain unchanged.

Keep the existing `BodySerializationMethod.JsonLines` API and `[Body(BodySerializationMethod.JsonLines)]` binding available, implementing the restored enumerable request writer through generated consumer methods.

Keep the public multipart attributes and wrapper constructors available, including these signatures and optional defaults:

- `StreamPart(Stream value, string fileName, string? contentType = null, string? name = null)`
- `ByteArrayPart(byte[] value, string fileName, string? contentType = null, string? name = null)`
- `FileInfoPart(FileInfo value, string fileName, string? contentType = null, string? name = null)`

The wrappers remain the explicit supported alternatives for stream, byte-array, and filesystem-backed multipart uploads. Their optional metadata and naming fallbacks remain compatible; callers must not be required to pass optional arguments explicitly. Keep `[Multipart]` and `[AliasAs]` usable without introducing new public inspection APIs or requiring consumers to access generator internals or direct request-construction helpers.
