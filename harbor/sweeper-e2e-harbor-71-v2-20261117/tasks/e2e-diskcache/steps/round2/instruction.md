## Task Description

Retire the queue-specific public operations on `diskcache.Cache`: `push`, `pull`, and `peek`. Queue workloads should use dedicated persistent collections rather than mix queue allocation and consumption with general-purpose cache storage. This change removes the raw Cache queue surface, not persistent queues themselves.

Keep all three entry points callable, but make their formerly supported invocations raise the built-in `NotImplementedError` instead of performing queue work. Preserve the working `Deque` interface and the default `Index.push`/`Index.pull` workflow, along with ordinary cache operations and their existing integrations.

## Requirement Changes

`Cache.push`, `Cache.pull`, and `Cache.peek` must reject calls whether optional arguments are omitted or explicitly supplied. Rejection applies to empty and populated caches, both `side='front'` and `side='back'`, and both unprefixed and string-prefixed operations. Expiration, tags, metadata flags, and `retry=True` must not provide alternative routes to successful queue operations.

- `Cache.push` must raise rather than allocate a key or store a value. This includes ordinary values and binary input streams supplied with `read=True`.
- `Cache.pull` must raise rather than return or remove an endpoint item.
- `Cache.peek` must raise rather than inspect and return an endpoint item.
- Empty-cache `pull` and `peek` calls must raise rather than return their fallback, including the default `(None, None)` fallback.

Rejection must not allocate or delete cache entries, change cache length, or disturb existing values. This includes ordinarily stored integer keys, strings resembling historical prefixed queue keys, neighboring prefixes, and unrelated keys. Tagged entries with a future expiration must likewise survive rejected calls with metadata and retry options enabled.

Stream rejection must occur without reading the supplied input through any reading or iteration operation. The stream position must remain unchanged; reading and then restoring its position is not sufficient.

The retirement is specific to the public Cache operations. It does not retire `Cache.get`, `Cache.peekitem`, ordinary key-value removal, or the retained persistent collection workflows. No particular exception message or reflection signature is required. Private helpers, internal aliases, and storage layout are not contractual.

## Features to Preserve

Ordinary Cache key-value operations remain available, including for keys that resemble former queue storage keys. `set` must continue returning `True` on successful storage; `get` must retrieve the corresponding value; `pop` must return and remove the addressed value; and `delete` must return `True` for an existing entry and `False` when that entry is already absent. Queue-shaped keys must not become reserved or otherwise restricted.

Preserve ordinary TTL maintenance independently of queue operations. Entries stored with a finite expiration must be removable through explicit expiration maintenance, while entries stored with `expire=None` survive that maintenance. The returned removal count must reflect the entries removed. Retain existing touch, tag indexing, tag eviction, and expiration behavior without introducing a new automatic cleanup obligation.

`Deque` remains a persistent double-ended queue. Construction from an iterable and directory with `maxlen=None` must work. Appending and prepending must preserve endpoint order; `peek` and `peekleft` return the back and front values without removal; `pop` and `popleft` return and remove the corresponding values; and iteration proceeds from front to back. Preserve its existing extension, rotation, reversal, indexed access and mutation, removal, counting, searching, comparison, copying, bounded-length, transaction, concurrent append, and reopen-persistence workflows. Its documented `.cache` property and `fromcache` behavior remain available.

Preserve the default Index queue workflow: successive default pushes followed by a default pull return the earliest pushed value as the value component of the returned key/value pair. This requirement does not impose Cache's retired exact numbering, prefix, metadata, or selectable-endpoint guarantees on Index. Retain Index's ordered mapping operations, views, first/last item operations, transactions, memoization, backing-cache access, concurrent mapping writes, and persistence across reopening.

Keep adjacent existing behavior unchanged: Cache lifecycle, CRUD and read modes, insertion-order inspection, sorted-key iteration, counters, memoization, statistics, settings, eviction, consistency checks, transactions, and supported thread/process workflows. Preserve FanoutCache and DjangoCache integrations, including their dedicated collection factories, existing storage serialization and file-backed workflows, synchronization and computation recipes, and pipelines combining Deque, Cache, and Index. This retirement does not add direct queue operations to FanoutCache or change dependencies.

## API Contract

The following existing invocation forms must remain callable and now raise built-in `NotImplementedError` without returning a queue result:

- `Cache.push(value, prefix=None, side='back', expire=None, read=False, tag=None, retry=False)`.
- `Cache.pull(prefix=None, default=(None, None), side='front', expire_time=False, tag=False, retry=False)`.
- `Cache.peek(prefix=None, default=(None, None), side='front', expire_time=False, tag=False, retry=False)`.

The displayed defaults identify supported calls, not required introspection output. Explicit front/back endpoints, string prefixes, positive expiration, tags, `read=True`, `expire_time=True`, `tag=True`, and `retry=True` do not bypass rejection. No new behavior is specified for previously unsupported argument combinations.

Retain `Deque(iterable=(), directory=None, maxlen=None)` and its value-returning endpoint operations. Retain default `Index.push(value)` and `Index.pull()`, with pull returning a `(key, value)` pair in FIFO order for that workflow.

Retain `Cache.expire(now=None, retry=False)` as a count-returning maintenance operation. An explicit future timestamp controls the expiration sweep; the default uses the current time. Ordinary Cache APIs retain their existing defaults, return shapes, missing-key behavior, and timeout boundaries rather than adopting the retired queue methods' rejection behavior.
