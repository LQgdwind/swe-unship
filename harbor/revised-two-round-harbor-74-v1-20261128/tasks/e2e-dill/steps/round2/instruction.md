## Task Description

Make dill’s extended serialization opt-in at the serialization call site. Importing dill must no longer expand the capabilities of the standard library’s pure-Python pickler, and `dill.extend` must no longer install or remove reducers in that pickler’s dispatch registry. Applications needing extended serialization must explicitly select dill’s own APIs.

Also implement the previously deferred support for serializing `functools.lru_cache`-decorated functions through dill. Reconstruct an equivalently configured, working cache wrapper without restoring the stock-pickler integration.

Modify the existing package rather than replacing its serialization machinery. Preserve its other public workflows. The environment is offline; use the standard library and already-installed tooling without installing dependencies.

## Requirement Changes

Importing dill must succeed normally and leave `pickle._Pickler.dispatch` unchanged from its pre-import contents. Remove the automatic installation of dill reducers into this registry.

Retain `dill.extend(use_dill=True)` as a compatibility no-op. The supported calls `dill.extend()`, `dill.extend(True)`, and `dill.extend(False)` must each return `None` without raising or changing the registry. Neither boolean value enables or disables stock-pickler integration anymore.

Preserve application-owned reducers already present at the time of each call. Their entries must retain their identity and continue to provide their existing stock-serialization behavior. Do not clear the registry, replace application reducers, or restore an earlier registry snapshot.

With an otherwise stock registry and no application-provided reducers for the objects involved, importing dill and calling `extend(True)` must not enable `pickle._Pickler` to serialize local lambdas, captured nested functions, locally created dynamic classes containing lambda methods, acquired thread locks, bare properties with lambda accessors, or mapping proxies. Unsupported serialization must raise an `Exception` during serialization; no specific subclass or message is required. This removes stock-pickler integration, not dill’s own support for these objects. It introduces no new contract for C-accelerated `pickle.Pickler` or `pickle.dumps`, and does not mandate private helper names, module organization, or internal-call restrictions.

Implement the deferred LRU-cache functionality through dill’s own serializer:

- Restore a distinct, callable cache wrapper with the original `maxsize` and `typed` configuration rather than resetting either to decorator defaults.
- Support default configuration, nondefault bounded capacity with normal LRU eviction, unbounded capacity (`maxsize=None`), and disabled caching (`maxsize=0`).
- Preserve typed-key behavior: with `typed=True`, otherwise equal arguments of different types occupy distinct cache entries.
- Preserve the wrapped callable’s behavior, including captured closure values. Repeated calls must exhibit the restored configuration’s normal hits, misses, capacity, and eviction behavior.
- Support this functionality through `dumps`/`loads`, stream-based `dump`/`load`, and `copy`.

Existing cached entries and hit counters need not be persisted. This functionality belongs to dill’s APIs only and must not modify the stock pickler’s dispatch registry.

## Features to Preserve

Direct dill serialization must retain the capabilities being removed from stock-pickler integration:

- Lambdas remain executable after reconstruction. Nested functions retain captured values and mutable closure state. Decorated, recursive, and generator functions retain their callable behavior; this does not add support for active generator objects.
- Preserve function attributes, keyword-only defaults, annotations, and existing `recurse=True` handling of referenced state.
- Dynamic classes remain reconstructible and instantiable, including hierarchies and lambda or closure methods. Preserve local classes with instance, static, and class methods; slotted classes and instances; concrete subclasses of abstract base classes; and builtin-subclass instances with their contents and custom attributes.
- An acquired `threading.Lock` remains held after reconstruction: nonblocking acquisition fails, and the reconstructed lock can be released. Preserve existing `threading.RLock` reentrant acquisition-count behavior without adding thread-ownership or scheduling guarantees.
- Properties retain getter/setter operation after reconstruction and attachment to a class, including absent optional deleter and documentation values. Bare staticmethod and classmethod descriptors retain their wrapped functions, and classmethod descriptors retain their descriptor type. No additional property-reflection guarantee is introduced.
- Mapping proxies retain their `types.MappingProxyType` type and mapping contents. This adds no aliasing guarantee with a separately serialized backing dictionary. Dictionary views remain serializable with their contents.

Preserve existing serialization of readable file handles, bound `super` objects, operator getters, dataclass instances and fields, executable code objects with their filename, and weak references serialized alongside a live referent. Preserve combinations such as partials of closures and nested defaultdict factories.

Module save/restore must continue to preserve namespace data and closures. Loading a saved module as a dictionary must retain recursive callables and references to externally named functions and classes. Keep source and diagnostic workflows within their existing boundaries, including lambda source retrieval, executable name-binding imports for builtins, referenced-global discovery, nested-code discovery, and identification of unpickleable items.

## API Contract

`dill.extend(use_dill=True)` remains public with the same default argument. Its default, explicit-`True`, and explicit-`False` forms return `None`, raise no exception, and leave `pickle._Pickler.dispatch` unchanged. Other argument forms are outside this change.

Retain existing serialization signatures and settings behavior, including `dumps(obj, protocol=None, byref=None, fmode=None, recurse=None, **kwds)` and `loads(str, ignore=None, **kwds)`. `dumps` returns serialized `bytes`; `loads` accepts that result and returns the reconstructed object. Omitted options continue to use existing dill settings. Keep `dump`, `load`, `copy`, `Pickler`, and `Unpickler` available with their existing semantic boundaries, extended by the cache-wrapper support described above.

`dill.pickles` continues to return a boolean. Ordinary mode may accept a serializable callable whose reconstruction is unequal to the original. `exact=True` requires equality-preserving reconstruction: it rejects such unequal callable reconstructions while accepting equality-preserving ordinary values.

`dill.check` continues to perform a real cross-process round-trip and return `None`. With `verbose=True`, a successful separate-process reload reports `SUCCESS`, not `LOAD FAILED`. Preserve existing module/session, source, and diagnostic entry points; removing stock-pickler integration must not disable their use of dill’s own serializer.
