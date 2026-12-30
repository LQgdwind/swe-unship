## Task Description

Retire content-selective receive helpers from `pwnlib.tubes.tube.tube` while preserving transport, buffering, explicit delimiter reads, plain line reads, and the existing tube multiplexer. Application-specific predicates and content filtering should live in application code rather than the transport abstraction.

This is an API retirement with callable compatibility boundaries, not removal of the method names. Previously valid calls to the retired operations must raise `NotImplementedError` without consuming buffered receive data. Apply the same behavior to their existing conversion wrappers, read aliases, and inherited availability on `pwnlib.tubes.mux.MuxChannel`.

## Requirement Changes

Retire these operations:

- `recvpred`: cumulative-byte predicate receiving.
- `recvregex`: stream regular-expression receiving, including capture results.
- `recvline_pred`: whole-line predicate selection.
- `recvline_contains`: line substring selection.
- `recvline_startswith`: line prefix selection.
- `recvline_endswith`: line suffix selection.
- `recvline_regex`: complete-line regular-expression selection.

Every existing entry point for these capabilities must remain callable and reject valid arguments with the built-in `NotImplementedError`. Do not return selected content, empty bytes, a match object, or a converted result instead. Conversion wrappers and aliases must propagate the retirement exception rather than fail during result conversion.

Rejection must leave preloaded receive bytes untouched and in their original order, available through `clean(0)`. Predicates supplied to the retired predicate operations must not be invoked, including through aliases and applicable conversion wrappers. These guarantees apply to ordinary tubes and both endpoints of publicly opened multiplexed channels.

The rejection contract applies with explicit or omitted timeout, both regex `exact` modes, and both stream-regex capture modes where supported. Line selectors must also reject calls with ending options omitted, either value of `drop`, or either value of `keepends` supplied separately. Conflicting ending arguments and other invalid-argument precedence are outside this task.

Do not classify `recvuntil` or ordinary `recvline` as retired content filters. Do not remove or replace the multiplexer feature as part of this change.

## Features to Preserve

Preserve existing imports for the tube package and its ordinary transport classes, together with these adjacent behaviors:

- `recv` returns available bytes up to the requested size; `recvn` returns the requested count when sufficient bytes are buffered. Sequential reads consume bytes in order and retain the unread tail.
- `recvuntil` supports a single delimiter or multiple delimiters, stopping at the earliest encountered delimiter. Its default `drop=False` includes the delimiter; `drop=True` excludes it. Bytes after the delimiter remain unread.
- `recvline` respects the configured `newline`, including multibyte line endings. Explicit `drop=False` retains the ending and `drop=True` removes it. Preserve ordinary channel line sending and receiving as well.
- `unrecv` prepends receive data. `clean(0)` returns and clears cached bytes without polling the underlying transport.
- `Buffer.add`, `get`, `unget`, and length retain FIFO retrieval, front insertion, and accurate remaining-byte counts. No chunk layout or storage-identity guarantee is required.

Preserve `TubeMultiplexer` and `MuxChannel` as existing APIs. Channels remain independent, bidirectional tube subclasses with matching integer `channel_id` values at their endpoints. Retain automatic unique IDs, explicit IDs, either-side initiation, interleaved traffic, large payloads, repeated small sends, and concurrent activity on different channels without corruption. The `channels` property remains a dictionary mapping IDs to channel objects.

Retain channel lifecycle behavior: closing a channel preserves already received data before EOF, signals remote EOF, prevents subsequent local sends, and does not close unrelated channels. Once remote closure is observed, sends and receives fail with `EOFError`. `shutdown('send')` prevents further sends while allowing receives; `connected` reflects directional state. Multiplexer closure is idempotent, closes the underlying tube, signals its channels, causes remote channels to observe EOF, and interrupts blocked acceptance with `EOFError`. Underlying transport death also propagates EOF.

Preserve per-channel flow control, including sender pause at the configured high-water threshold, resumption after draining to or below the low-water threshold, and `TimeoutError` when a paused sender's timeout expires. Pausing one channel must not block another. Preserve configured watermark properties and channel statistics: a dictionary containing exactly `bytes_sent`, `bytes_received`, `frames_sent`, and `frames_received`, initially zero, with byte totals tracking traffic and frame totals tracking sends and remote data deliveries.

Preserve channel receive timeout returning `b''`, availability checks through `can_recv`, and the `tube.mux(**kwargs)` convenience API with constructor keyword forwarding. This task adds no new incomplete-line EOF policy, warning text, private-state requirements, or watermark semantics beyond the existing public behavior.

In the final API, channel statistics continue to contain exactly the four documented keys. Public channel opening and acceptance may coordinate concurrently; no acknowledgement-before-acceptance sequencing is required. Reads may return any positive number of available bytes up to the requested maximum.

## API Contract

Retain calling compatibility for these methods on `tube`, with `default` denoting the existing `Timeout.default` sentinel:

- `recvpred(self, pred, timeout=default)`
- `recvregex(self, regex, exact=False, timeout=default, capture=False)`
- `recvline_pred(self, pred, keepends=None, drop=None, timeout=default)`
- `recvline_contains(self, items, keepends=None, drop=None, timeout=default)`
- `recvline_startswith(self, delims, keepends=None, drop=None, timeout=default)`
- `recvline_endswith(self, delims, keepends=None, drop=None, timeout=default)`
- `recvline_regex(self, regex, exact=False, keepends=None, drop=None, timeout=default)`

For each method except `recvline_pred`, the retirement also covers its existing `b` and `S` suffix forms and all corresponding `read` aliases. Thus both base and suffixed names obtained by replacing `recv` with `read` remain callable rejection boundaries. For `recvline_pred`, only `recvline_pred` and `readline_pred` belong to this surface; adding nonexistent conversion forms is not required. The same contract applies through `MuxChannel` inheritance. No exact exception message, annotation, signature-inspection representation, or wrapper implementation is required.

Retain `TubeMultiplexer(underlying, max_channels=256, high_water_mark=1048576, low_water_mark=262144)`: non-tube input raises `TypeError`; capacity outside `[1, 65535]` or low watermark above high raises `ValueError`. `open_channel(channel_id=None, timeout=None)` returns a channel after acknowledgement, raises `TimeoutError` for acknowledgement timeout, and raises `EOFError` when closed. Explicit IDs must be integers in `[1, 65535]`; non-integers raise `TypeError`, while reserved, out-of-range, duplicate, or capacity-exceeding requests raise `ValueError`. `accept_channel(timeout=None)` returns a channel, returns `None` on timeout, and raises `EOFError` when closed.

Retain `Buffer.set_watermarks(high=None, low=None)` and its public properties. Unset thresholds are `None` and their predicates are false. `over_high_water` uses size greater than or equal to high; `under_low_water` uses size less than or equal to low. Supplying low above high raises `ValueError`.
