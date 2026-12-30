## Task Description
Update Waitress 3.0.2, the pure-Python, multi-threaded WSGI server, for the second round of this task.

Deployment gateways will now own reconstruction of the external request origin. Remove trusted-proxy origin reconstruction from Waitress's public HTTP-to-WSGI processing while retaining forwarding-header sanitization and compatible configuration inputs.

Also implement the original automatic response `Date` requirement that was deferred from round one. Round one omitted automatic Date generation, but retained application-supplied Date handling and the original proxy-origin reconstruction behavior. In this round, automatic Date generation becomes required and proxy-origin reconstruction is retired. These are separate changes; neither replaces the other.

Work in the existing implementation. The environment is offline, and Waitress must continue to use only the Python standard library at runtime. Do not download or install dependencies.

## Requirement Changes
**Retire trusted-proxy origin reconstruction.** At the public `waitress.create_server` HTTP-to-WSGI boundary, stop using the following request headers to reconstruct the client address, authority, scheme, or port:

- `X-Forwarded-For`
- `X-Forwarded-Host`
- `X-Forwarded-Proto`
- `X-Forwarded-Port`
- RFC 7239 `Forwarded`

For otherwise identical requests to the same server, adding this forwarding metadata must leave `REMOTE_ADDR`, `SERVER_NAME`, `HTTP_HOST`, `SERVER_PORT`, and `wsgi.url_scheme` equal to their values without the metadata. The comparison keeps the ordinary Host header and request target unchanged. Origin information must therefore continue to come from the normal connection, request, and local configuration rather than these forwarding headers.

In particular:

- Do not replace `REMOTE_ADDR` with a single forwarded address or select an address from a forwarded chain using `trusted_proxy_count`.
- Do not reconstruct `HTTP_HOST` or `SERVER_NAME` from `X-Forwarded-Host`.
- Do not change `wsgi.url_scheme` from `X-Forwarded-Proto`, or infer origin values from that forwarded scheme.
- Do not replace `SERVER_PORT` from `X-Forwarded-Port`.
- Do not reconstruct origin fields from the `for`, `host`, or `proto` components of a valid structured `Forwarded` element, including a host with an explicit port.

Continue accepting the valid explicit compatibility configurations involved in this behavior: wildcard or nonmatching trusted peers, explicit positive trusted-proxy counts, supported lowercase header-name selections for the individual X-Forwarded headers or `forwarded`, and either explicit clearing setting. Do not implement retirement by rejecting these valid configurations or otherwise valid requests. A successful application response must remain successful.

**Keep clearing independent of trust and interpretation.** For the five forwarding headers listed above:

- With `clear_untrusted_proxy_headers=True` explicitly configured, remove their corresponding `HTTP_*` entries before invoking the application, including when the peer is trusted or a header is named in `trusted_proxy_headers`.
- With `clear_untrusted_proxy_headers=False` explicitly configured, retain their original values as ordinary `HTTP_*` entries, without using them to reconstruct origin fields.

These rules apply when forwarding headers appear individually or together. Retaining raw metadata is not permission to interpret it.

This is a change to observable request processing, not a new public contract for internal proxy helpers. Do not expand the retirement into additional header families, stricter configuration rejection, new malformed-header or logging guarantees, or new guarantees for omitted proxy options. Existing obligations outside the stated change remain in force.

**Implement deferred automatic Date generation.** Restore the original requirement: every response without an application-supplied `Date` header must include exactly one automatically generated `Date` containing the current time in RFC 7231 HTTP-date form, using GMT and whole-second precision. It must reflect the response's current time, not a fixed historical value.

This must work for known-length responses, streaming responses, HEAD responses, HTTP/1.0 responses, server-generated error responses, and responses using the WSGI `write()` callable. Decide whether generation is needed independently for each response. An earlier response with an application-supplied Date on a persistent connection must not suppress generation for a later response that lacks one.

## Features to Preserve
Preserve all original server requirements except the explicitly retired proxy-origin reconstruction behavior. Automatic Date generation is the only original functionality deferred from round one, and it is required in this round.

Preserve these adjacent behaviors in particular:

- For nontrusted peers, explicitly enabled clearing removes forwarding metadata, while explicitly disabled clearing retains its original values without origin reconstruction.
- Forwarding-header sanitization must not remove or corrupt ordinary request headers. Normal mapping to WSGI keys, such as `Accept` to `HTTP_ACCEPT` and custom headers to their corresponding `HTTP_*` keys, remains intact.
- An explicitly configured local `url_scheme` remains effective independently of forwarding metadata.
- An application-supplied Date value remains unchanged, without an additional generated Date. Recognize the header case-insensitively. This behavior was required in round one and remains required now.
- Adding Date must not change response status, body bytes, Content-Length behavior, chunked streaming, HEAD body suppression, HTTP/1.0 framing and connection closure, WSGI `write()` ordering, or persistent-connection behavior.
- Server-generated errors must retain their existing status and body behavior, including protection against exposing application exception details when traceback exposure is disabled.

Retain the remaining original APIs, configuration behavior, request parsing and framing, WSGI environment construction, response headers and body handling, HTTP version support, connection management, limits, buffering, CLI behavior, and concurrency. Removing proxy interpretation must not bypass application execution or discard unrelated status and body behavior.

## API Contract
Keep the existing public entry points:

- `waitress.serve(app, **kw)` creates the server and blocks while running its event loop.
- `waitress.create_server(app, **kw)` creates and returns a server without blocking. The returned server retains `run()`, `close()`, `effective_host`, and `effective_port`.
- WSGI applications retain the `(environ, start_response) -> iterable` interface and the existing `start_response` and `write()` behavior.

Continue accepting the existing relevant configuration keywords, including `host`, `port`, `threads`, `trusted_proxy`, `trusted_proxy_count`, `trusted_proxy_headers`, `clear_untrusted_proxy_headers`, and `url_scheme`, with compatible input types and valid combinations. No new API is needed.

At the application boundary, forwarding metadata must not change `REMOTE_ADDR`, `SERVER_NAME`, `HTTP_HOST`, `SERVER_PORT`, or `wsgi.url_scheme` relative to an otherwise identical request without that metadata. Clearing controls only whether the forwarding metadata is available as ordinary request-header entries: `HTTP_X_FORWARDED_FOR`, `HTTP_X_FORWARDED_HOST`, `HTTP_X_FORWARDED_PROTO`, `HTTP_X_FORWARDED_PORT`, and `HTTP_FORWARDED`.

At the response boundary, generate one current RFC 7231 Date when the application supplies none. If the application supplies a Date, preserve its value and do not add another. Apply this rule per response without changing existing response framing or connection semantics.
