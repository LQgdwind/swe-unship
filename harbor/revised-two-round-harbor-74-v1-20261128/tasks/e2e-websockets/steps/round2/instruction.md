## Task Description
Complete the supplied first-round `websockets` implementation by restoring the original asyncio server capability deferred from round one, while retiring permessage-deflate execution and explicit synchronous compression opt-in.

Round one intentionally omitted the asyncio server, its paired server/client usage, and dependent exports. It retained the asyncio client, synchronous client/server APIs, Sans-I/O core, compression functionality, and shared utilities. Restore the deferred server functionality in this round; adding retirement exceptions alone is not sufficient. The deferred server capability and the retired compression capabilities are separate requirements.

Compression retirement reduces compression-related CPU consumption and security exposure. Ordinary WebSocket communication must remain usable, and the public compression classes must remain available. Preserve all original requirements except the specific compression capabilities retired below.

The project remains pure Python with standard-library dependencies. Work offline; do not install packages or require network access.

## Requirement Changes
Restore the original asyncio server API in `websockets.asyncio.server`, including `serve(handler, host, port, ...)`, its asynchronous context-manager lifecycle, and the corresponding public exports. Restore dependent routing code and exports omitted with the server without broadening their original scope. Handlers must support awaited `recv()` and `send(message)`, asynchronous iteration, text and binary messages, and sending a message before receiving one. The server must interoperate with both the retained asyncio client and the synchronous client. Binding to an ephemeral port must expose the actual bound address through `server.sockets`; leaving the server context must close its listening sockets. Restore the original paired asyncio echo-server/client usage as functional behavior.

Retire outgoing permessage-deflate compression, incoming decompression, client compression-offer production, server compression-offer acceptance, and client compression-response acceptance at the public method boundaries specified in the API Contract. The specified invocations must raise `NotImplementedError` rather than return transformed frames or negotiated results.

Keep `PerMessageDeflate` importable and constructible through its four-argument context-takeover/window-size interface. Construction with both no-context-takeover flags set to `True` and both window sizes set to 15 must succeed. Keep default construction of `ClientPerMessageDeflateFactory` and `ServerPerMessageDeflateFactory`. Import or construction failures are not substitutes for invocation-level rejection.

Remove explicit synchronous opt-in through `compression="deflate"`:

- `websockets.sync.client.connect` must raise `ValueError` during the direct call rather than return a connection, including when an ordinary server is available.
- `websockets.sync.server.serve` must raise `ValueError` during the direct call rather than return a server.

Do not defer these errors until context-manager entry or exit, message exchange, or cleanup.

Calls omitting compression arguments must continue supporting ordinary communication without exposing retired-operation failures or using retired compression output in communication. Text and binary traffic must retain ordinary uncompressed frame payloads and unset reserved bits, including between default library endpoints across all synchronous and asyncio client/server pairings in both directions. Successful message delivery alone is not sufficient to establish non-use of compression. Independent peers that negotiate no extension must also remain interoperable. No exact internal default configuration or blanket ban on effect-free private computation is prescribed; the contract concerns rejection, non-use, and observable effects.

Keep the retirement scope limited to these five extension operations and two synchronous opt-in boundaries. This task introduces no separate asyncio compression-keyword rejection contract, additional malformed compression-input guarantees, optional compression-configuration guarantees, or requirements for compression convenience helpers. Do not ban the compression name from generic header data. No exact retirement exception message, reflection signature, annotation, or internal import alias is required.

## Features to Preserve
Preserve every original obligation outside the explicitly retired capabilities, including these adjacent boundaries:

- Ordinary synchronous and asyncio communication with compression arguments omitted continues exchanging text and binary messages with correct contents. Preserve context-manager usage, connection iteration, and the existing `send`/`recv` interfaces. Larger text and binary exchanges must retain their payloads without introducing additional wire-length inspection requirements or an additional concrete binary result type.
- The existing asyncio client remains usable with a synchronous server. Restoring the asyncio server must not replace or break that independent client capability.
- Synchronous servers retain their listening socket and bound address through `server.socket`. `shutdown()` interrupts a blocked serving loop so a thread running `serve_forever()` can terminate promptly, and closes the listening socket. Context-manager cleanup remains usable alongside explicit shutdown.
- Public Sans-I/O client and server APIs complete the opening handshake, reach `State.OPEN`, and deliver subsequent text as `Frame` events with the correct opcode and payload. Queued outgoing data remains an ordered iterable of transportable byte chunks, rather than a single concatenated byte string.
- Uncompressed text, binary, and continuation frames retain serialization and generator-based parsing. Preserve payloads, opcodes, and FIN bits, including fragmented messages. Masked serialization must set the mask bit, include a four-byte masking key, and actually XOR the payload with that key; parsing recovers the original payload. No particular randomness implementation is prescribed.
- Preserve `ProtocolError` for reserved bits set without an extension, control-frame payloads exceeding 125 bytes, and a close payload containing only one byte of its status code. Close serialization and parsing retain status codes and reasons. An empty close payload represents `CloseCode.NO_STATUS_RCVD` with an empty reason.
- Closing handshakes continue echoing close codes and reasons and reaching `State.CLOSED` after transport EOF. Argument-free `send_close()` emits an empty close payload, and completed endpoints expose the no-status result. Passing a close reason without a code remains an error. Ping handling automatically produces matching pongs. The synchronous `ping` result remains waitable, and communication remains usable afterward.
- Generic extension and subprotocol codecs retain parse/build stability. Preserve parameter names, `None` for valueless parameters, textual meaning for valued parameters, and subprotocol token order. The `permessage-deflate` token and its window-size parameter names remain valid generic header data. Do not introduce stricter value types or additional extension-parameter ordering rules.
- `Headers` retains case-insensitive access and membership, append-on-assignment multi-value behavior, `MultipleValuesError` for ambiguous single-value access, ordered `get_all` results, deletion of all values for a key, insertion-ordered `raw_items`, independent copies, and text/byte HTTP serialization.

Retain HTTP request/response serialization and generator-based parsing; WebSocket URI parsing for schemes, default ports, paths, queries, and user information; `InvalidURI` rejection of unsupported schemes; RFC 6455 handshake-key and masking utilities; and shared stream utilities. The CLI retains ordinary connections, its `Connected to <uri>.` banner, and successful `--version` output in `websockets <version>` form. These are preservation requirements, not a request to expand unrelated APIs.

## API Contract
The restored `websockets.asyncio.server.serve(handler, host, port, ...)` is an asynchronous context manager yielding a `Server`. Its `sockets` property exposes the listening sockets and their bound addresses. Each accepted connection supports awaited `recv()` and `send(message)` and asynchronous iteration over incoming messages. Text remains text, and binary messages preserve their bytes. Handlers may initiate communication before receiving a message. Context exit shuts down the server and closes the listening sockets. Ordinary asyncio and synchronous clients must interoperate with this server when compression arguments are omitted.

The retained compression interfaces are in `websockets.extensions.permessage_deflate`:

- `PerMessageDeflate(remote_no_context_takeover, local_no_context_takeover, remote_max_window_bits, local_max_window_bits)` remains constructible with both no-context-takeover flags set to `True` and both window sizes set to 15. Its extension name remains `permessage-deflate`.
- For that construction, `PerMessageDeflate.encode(frame)` raises `NotImplementedError` instead of compressing an outgoing final text frame containing repetitive UTF-8 bytes with all reserved bits unset.
- For that construction, `PerMessageDeflate.decode(frame)` raises `NotImplementedError` instead of decompressing a valid compressed final text frame marked with RSV1, with the other reserved bits unset. Valid raw-DEFLATE input with the permessage-deflate sync-flush trailer removed must be rejected at decoding; this must not depend on invoking the retired encoder first.
- After successful default construction, `ClientPerMessageDeflateFactory.get_request_params()` raises `NotImplementedError` rather than producing a compression offer.
- After successful default construction, `ServerPerMessageDeflateFactory.process_request_params(params, accepted_extensions)` raises `NotImplementedError` for default offer acceptance, including an offer containing only valueless `client_max_window_bits` with no previously accepted extensions.
- After successful default construction, `ClientPerMessageDeflateFactory.process_response_params(params, accepted_extensions)` raises `NotImplementedError` for default response acceptance with no response parameters or previously accepted extensions.

These negotiation invocations no longer return offer parameters, accepted response parameters, or negotiated extensions. The specified frame invocations no longer return compressed or decompressed frames.

For ordinary synchronous calls with compression omitted, `websockets.sync.client.connect(uri, ...)` continues returning a context-manageable `ClientConnection`, and `websockets.sync.server.serve(handler, host, port, ...)` continues returning a context-manageable `Server`. Their explicit `compression="deflate"` forms instead raise `ValueError` at invocation. Ordinary asyncio calls with compression omitted retain asynchronous context-manager communication behavior.
