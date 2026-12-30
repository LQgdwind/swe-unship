## Task Description

Restore HTTP/1.1 upgrade support and retire application-initiated outbound server push in the h2 HTTP/2 library. Applications should deliver resources through ordinary client-initiated requests rather than create speculative pushed responses. Keep inbound server-push interoperability intact.

Retain `h2.connection.H2Connection.push_stream` as a callable public entry point, but make formerly valid outbound server-push calls raise the existing `h2.exceptions.ProtocolError`. Removing remote push parsing or suppressing push events does not satisfy this requirement.

The library must remain Sans-I/O: applications supply incoming bytes through `receive_data()` and obtain queued outgoing bytes through `data_to_send()`.

## Requirement Changes

Implement the original HTTP/1.1 upgrade feature omitted from the first round:

- On a client, `initiate_upgrade_connection(settings_header=None)` returns the base64url-encoded client settings as bytes suitable for the HTTP2-Settings header and queues the HTTP/2 connection preface.
- On a server, `initiate_upgrade_connection(settings_header=<bytes>)` accepts the client's settings header and initializes the connection using those settings.
- Initialize implicit stream 1 in the appropriate half-closed state for the completed upgraded request, allowing the server to send its response and the client to receive it.
- Support response headers, streaming response data, trailers, and stream completion on the upgraded connection. Subsequent ordinary client requests must use normal stream allocation and remain independent of the upgraded response.

Retire outbound server push at the public `push_stream` boundary. Required rejection covers positional calls supplying a parent stream ID, a proposed promised-stream ID, and complete valid promised request headers, under these conditions:

- The server connection has completed its handshake.
- An ordinary client request is established.
- The proposed ID is a fresh even server stream ID obtained from `get_next_available_stream_id()`.
- The client has not disabled push.

Reject these calls both after the request upload has ended and while it remains open. Rejection must also remain effective on repeated attempts and attempts associated with different established parent requests.

After preceding handshake and request traffic has been drained, rejection must queue no outbound bytes, leave `get_next_available_stream_id()` unchanged, and create no promised stream. The absence of that stream must be observable through `local_flow_control_window(proposed_id)` raising the existing `NoSuchStreamError`.

The parent request must remain usable for an ordinary response. If its upload was open when push was attempted, that upload must still be able to complete before the response. Apply the same rejection and non-effects to a push attempted on implicit stream 1 after HTTP/1.1 upgrade, without preventing delivery of the upgraded response.

## Features to Preserve

Preserve all original requirements except the explicitly retired outbound push producer. HTTP/1.1 upgrade is restored in this round rather than removed.

Ordinary request/response traffic, independent multiplexed streams, streaming bodies, trailers, header compression and decoding, flow control, SETTINGS negotiation, ping, concurrent-stream limits, stream allocation and counting, reset isolation, error handling, GOAWAY behavior, priority handling, alternative-service advertisement, and output buffering must continue working under their original contracts. Multiple ordinary requests must retain correct response and body associations even when responses arrive in reverse request order.

Preserve configured header representations: event headers are bytes tuples with `header_encoding=None` and string tuples with `header_encoding="utf-8"`. Ordinary responses and trailers must retain their configured representation, including after a rejected push attempt.

Preserve inbound remote push independently of the retired local producer. A client receiving a valid remote PUSH_PROMISE followed by the promised response must still emit `PushedStreamReceived` with the parent ID, promised ID, and promised request headers, followed by the promised response, body, and stream-ending events. Preserve this behavior for both bytes and UTF-8 header representations.

An explicit client `ENABLE_PUSH=0` update must continue to make attempted server push raise `ProtocolError`. Neither peer is required to include ENABLE_PUSH in its initial SETTINGS advertisement, and no particular initial ENABLE_PUSH advertisement value is required.

## API Contract

Keep `H2Connection.push_stream` callable positionally with a parent stream ID, promised stream ID, and promised request headers. Complete valid promised request headers include `:method`, `:path`, `:scheme`, and `:authority`. For the formerly valid calls described above, raise the existing `h2.exceptions.ProtocolError`; returning successfully without initiating a push is not sufficient.

The rejection boundary includes the observable non-effects specified above: no newly queued bytes after previously queued traffic has been drained, no allocator advancement, no promised stream, and continued usability of the parent request. Do not replace these observations with a requirement about internal implementation structure.

No new reflection-signature, annotation, keyword-parameter-spelling, internal-helper, or exact exception-message requirement is imposed. This change does not prescribe additional behavior for malformed headers, invalid stream IDs, nonexistent parents, or precedence among invalid inputs.

Restore `H2Connection.initiate_upgrade_connection(settings_header=None)` with the client and server behavior described above. Clients receive the settings-header bytes; servers accept those bytes and return `None`. Both sides prepare the appropriate connection output and implicit stream state for upgraded response delivery.

Continue to use the existing public connection, configuration, settings, event, and exception APIs. Retain ordinary server stream-ID allocation and its even-ID behavior even though application-initiated push is retired.
