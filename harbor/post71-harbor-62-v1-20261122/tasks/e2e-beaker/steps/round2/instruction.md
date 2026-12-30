## Task Description

Retire automatic function-result caching through named-region decorators in Beaker. Applications using named regions should obtain a `Cache` explicitly through `CacheManager.get_cache_region()` and perform cache reads, writes, and removal through that object. Keep the independent `CacheManager.cache()` decorator for applications that supply caching options directly.

This is a targeted capability removal, not a redesign of caching, configuration, sessions, or middleware. The retired public entry points must remain importable and callable, but must reject use with `NotImplementedError`. Explicit region configuration and region-backed cache access remain supported.

## Requirement Changes

Retire both named-region decorator factories: module-level `beaker.cache.cache_region(region, *args)` and manager-bound `CacheManager.region(region, *args)`. Calling either factory must raise `NotImplementedError` immediately. Rejection must occur at factory invocation, before any decorator is applied or wrapped function executes; returning a decorator that fails later is not acceptable.

This rejection applies to configured memory regions, regions explicitly configured with `enabled=False`, and unconfigured regions. Disabling a region must not restore a bypass decorator, and an unknown region must not defer rejection until a function call.

Also retire decorator-specific invalidation through module-level `beaker.cache.region_invalidate(namespace, region, *args)` and manager-bound `CacheManager.region_invalidate(namespace, region, *args)`. These entry points must reject positional calls with `NotImplementedError`, rather than successfully invalidating values. This includes string namespaces and ordinary functions supplied with a configured memory region, and string namespaces supplied with an unconfigured region. An ordinary function must not need decorator-generated metadata to receive the retirement error. Unknown-region lookup must not leak `KeyError`, and missing function metadata must not leak `AttributeError` instead.

The entire named-region function-decoration capability is removed, including its associated invalidation. Its former successful caching workflows are not preservation obligations. Do not extend their argument-handling guarantees to the independent direct-options decorator.

## Features to Preserve

Explicit region-backed access remains functional. `CacheManager.get_cache_region(name, region)` must return a usable `Cache` using the selected region configuration. Memory and file-backed region caches must retain backend-separated values even when they use the same namespace and key. File-backed regions continue accepting `data_dir` and explicit expiration settings. Different region names alone do not establish a new storage-isolation guarantee. An unconfigured region must still raise `BeakerException` through this explicit-access API.

Preserve `CacheManager.cache()` with an explicit memory backend and expiration, without requiring preconfigured regions. Repeated identical positional calls must reuse the cached result without another function execution. Different positional arguments must compute separate results, which are then reused on repetition. This task introduces no requirement for keyword normalization, receiver exclusion, or `CacheManager.invalidate()` on this path; retaining that invalidation method is not a prerequisite.

Preserve configuration parsing independently of decoration. `parse_cache_config_options()` must continue stripping `cache.` prefixes, coercing supplied decimal-string expiration values to integers, and extracting comma-separated region names with surrounding whitespace removed. Top-level backend and expiration options remain available in the result. Per-region backend, expiration, and `data_dir` options must appear under `cache_regions` with the supplied values and required integer coercion. Mixed file and memory region configurations remain supported. Do not introduce additional omitted-field defaults or unrelated validation requirements.

Ordinary explicit `Cache` operations remain unchanged: creation on a miss through `createfunc`, reuse before expiration, expiration-driven recreation, and `KeyError` for a missing key without a creator. Preserve existing dictionary-style operations, membership, `has_key()`, removal, and clearing. Keep memory, DBM, and file cache behavior, including DBM persistence across instances, file storage of complex objects, backend independence, and concurrent file-cache access. Existing Redis, Memcached, and SQLAlchemy cache operations remain outside the removal scope, as do Redis session persistence and cache expiration.

Preserve existing `Session`, `SignedCookie`, `SessionMiddleware`, and `CacheMiddleware` behavior within their established boundaries:

- Session save/load, reverting unsaved changes, ID regeneration with data retained, lookup by ID, timeout expiry, invalidation, deletion, and subsequent empty-session behavior remain intact. Memory and file session backends remain independent, including when one session is invalidated.
- Explicit saving continues to persist data and emit the configured cookie. Merely accessing an unsaved session must not start emitting a cookie. Automatic saving, read-only persistence, and activity-based timeout renewal retain their existing behavior. Independent clients must retain separate session data.
- Signed cookies continue round-tripping values and returning the falsy `InvalidSignature` result for tampered signed values. Signing-only and encrypted cookie sessions remain supported. Changing `validate_key` must reject an earlier signed payload rather than expose its session data.
- Existing encrypted file-session workflows, including the `cryptography` backend, JSON session serialization, and cookie-session serialization of nested data remain supported. With `invalidate_corrupt=True`, corrupt stored session data is discarded and the replacement session remains usable and persistable.
- Configured cookie names, domains, and paths remain effective. Cache and session middleware continue exposing their existing environment interfaces and cooperating when stacked.

## API Contract

The four retired entry points remain public callables. Their documented positional invocation forms must remain usable to obtain the retirement diagnostic. No exact exception message, reflection signature, parameter spelling, annotation form, or keyword-call form is required. Factory calls return no decorator; invalidation calls return no normal result and perform no successful invalidation.

`CacheManager.get_cache_region(name, region)` continues returning a `Cache` for a region configured on that manager and raising public `BeakerException` when the region is absent. This error boundary is intentionally distinct from the retired entry points' `NotImplementedError` behavior.

`CacheManager.cache(*args, **kwargs)` continues returning a functioning direct-options decorator within the positional-call contract described above. `Cache(namespace, type='memory', expire=None, **nsargs)` retains its existing constructor boundary. `Cache.get(key, createfunc=creator)` returns the creator's result on a miss and stores it for subsequent valid reads; missing-key access with `createfunc=None` raises `KeyError`.

`beaker.util.parse_cache_config_options(config)` continues returning an options dictionary, with extracted region configurations in `options['cache_regions']`. Internal helpers, import aliases, cache-key representations, and source layout are not public compatibility requirements.
