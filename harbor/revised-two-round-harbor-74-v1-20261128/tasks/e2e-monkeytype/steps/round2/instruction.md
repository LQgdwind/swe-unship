## Task Description

Update MonkeyType’s runtime type collection in two ways: restore randomized call sampling deferred from round one, and retire payload-derived type inference for exact built-in containers collected with `max_typed_dict_size=0`.

The first-round implementation retained the sampling argument and configuration API but collected every eligible invocation. Implement probabilistic sampling now, while preserving normal execution and the information recorded for selected invocations.

For the container change, report the container’s class instead of deriving a parameterized annotation from its contents. This simplifies collected runtime annotations without removing support for explicit generic annotations in encoding, rewriting, or stub generation. Keep MonkeyType’s tracing, storage, configuration, and stub-generation facilities available.

The environment is offline. Dependencies, including `mypy_extensions` and `libcst>=0.4.4`, are already installed; do not install anything. Preserve the offline project setup.

## Requirement Changes

**Restore randomized sampling.** For a positive integer `sample_rate` greater than one, independently select each eligible invocation for tracing with probability `1 / sample_rate`. Sampling must produce a random subset, not a deterministic stride. Different invocations, including nested calls, receive independent selections; a child’s selection must not simply inherit its parent’s decision. `None` and `1` retain unsampled collection of all eligible invocations.

Sampling controls collection, not execution. Every target invocation must still execute normally, produce its normal result or exception, and retain its normal application side effects. Selected invocations must retain their callable identity and normal argument, return, and yield annotations. Sampling must compose with code filtering, configuration forwarding, logging, and persistence.

Treat a generator’s initial entry and subsequent resumptions as one invocation. Make its selection once, at initial entry. An included invocation retains all yielded-type information and its final return information; an excluded invocation must not become included on a later resume.

**Retire structural runtime container inference at the specified boundary.** Change `monkeytype.typing.get_type(obj, max_typed_dict_size)` so that, with `max_typed_dict_size` explicitly set to `0`, values whose exact runtime class is `list`, `set`, `dict`, or `tuple` return that bare built-in class by identity. These remain successful calls: exceptions, sentinels, and parameterized typing annotations are not substitutes for the required class.

This rule covers empty and nonempty containers, homogeneous and heterogeneous contents, and containers holding nested containers. The result identifies only the outer container class; payload contents must no longer determine generic parameters in this scope. This is an observable-result contract, not a prescription for private traversal mechanics.

Apply the same rule during actual tracing configured with `max_typed_dict_size=0`. A successfully executed, selected invocation must produce its completed trace with the original callable identity and bare classes for affected container arguments and returns. In particular, an invocation accepting an exact built-in list and returning an exact built-in dictionary must record `list` for that argument and `dict` for its return. Preserve the callable’s execution and returned value; silently dropping its trace or raising a collection exception does not satisfy the change.

The removal targets exact built-in classes at the specified setting. Subclasses, other container classes, and other settings are not additional removal targets. This does not impose an unconditional unchanged-result guarantee on annotations that recursively incorporate an affected built-in value. Do not broaden the removal into a prohibition on explicit generic annotations downstream.

## Features to Preserve

- **Non-container inference.** Integer, string, floating-point, boolean, and `None` values retain `int`, `str`, `float`, `bool`, and `type(None)` annotations, respectively. Class objects retain `Type` annotations. Functions, built-in functions, bound methods, and callable instances map to `Callable`; ordinary noncallable instances retain their class. Callable-signature introspection is not required.
- **Explicit annotation shrinking.** Keep `shrink_types` independent of runtime container inference. Preserve deduplication, single-type reduction, union formation for distinct types, and optional-type formation when combining a type with `NoneType`. Annotation equality must not depend on union member ordering.
- **Encoding.** Preserve round trips for existing scalar annotations, `NoneType`, optional annotations, parameterized lists, sets, dictionaries, positional tuples, and supported nested combinations. Preserve callable identity and argument and return annotations through `CallTraceRow` conversion. Malformed encoded input must raise through the existing lookup/value or `MonkeyTypeError` boundary rather than silently produce a successful type result. Do not introduce a new serialized representation merely for this change.
- **Tracing lifecycle.** Preserve callable resolution, argument collection, return collection, generator-yield collection, and trace identity for ordinary functions and methods. Keep call-chain and recursive tracing, with a separate trace for each collected invocation. Restore the previous profiler and flush the logger when leaving a tracing context, including exceptional exit. Exceptions from the target must propagate normally. An invocation that raises retains its argument annotations and has `return_type=None`, distinct from `type(None)` for a normal return of `None`; a nongenerator’s `yield_type` remains unset.
- **Storage and logging.** Preserve SQLite persistence and retrieval, duplicate elimination, module filtering, qualified-name-prefix filtering, query limits, and module listing by recency. Selected traces must remain deliverable and retrievable through the existing public interfaces. Flushing delivered pending work must not cause it to be delivered again on a subsequent flush. The store logger continues skipping functions from `__main__`.
- **Configuration.** Keep the configuration-based `monkeytype.trace()` wrapper and its forwarding of the logger, code filter, sampling rate, and typed-dictionary size. Preserve `DefaultConfig`’s SQLite backend, `MT_DB_PATH` support, default database path, and default rewriter. The default code filter continues accepting user code and excluding standard-library and site-packages code.
- **Explicit generics in stubs.** Caller-created traces containing parameterized container annotations remain valid inputs to stub generation, including with `max_typed_dict_size=0`, `ExistingAnnotationStrategy.REPLICATE`, and `NoOpRewriter()`. Preserve those annotations on their intended parameter and return positions; the runtime-inference change must not erase or relocate them.
- **Stub construction and rendering.** Preserve construction from callable definitions, existing annotations, unannotated parameter names, aggregation across traces, and function-name regex filtering in `StubIndexBuilder`. Keep module and class rendering, alphabetically sorted and indented class methods, method-kind decorators, async rendering, and unannotated receiver parameters. Types from another module render by bare name with the corresponding `from <module> import <Name>` import.
- **Existing annotation strategies.** `REPLICATE` preserves existing annotations and fills unannotated positions from traces; `IGNORE` replaces existing annotations with traced annotations; `OMIT` omits annotations for already-annotated positions while filling unannotated positions.
- **Explicit annotation rewriting.** The default rewriter continues converting `Generator[T, None, None]` to `Iterator[T]`, while retaining generator annotations with meaningful send or return types. Preserve removal of redundant empty list, dictionary, and set alternatives from unions with concrete alternatives, merging of dictionaries with the same key type, ordinary scalar unions, and existing large-union simplification. `NoOpRewriter` remains an identity rewriter.
- **CLI and source application.** Keep `run`, `stub`, `apply`, and `list-modules`, including scalar signature inference and heterogeneous scalar unions. `apply --pep_563` continues applying external-class annotations while moving newly introduced annotation imports into an indented `if TYPE_CHECKING:` block, adding `from typing import TYPE_CHECKING`, and removing those new imports from module top level. Other source content must remain unchanged by that import transformation.

## API Contract

**Type inference and rewriting**

- `monkeytype.typing.get_type(obj, max_typed_dict_size)` remains available with both arguments required. With the second argument explicitly `0`, exact built-in container values return their respective class objects. Retain the non-container behavior described above.
- `shrink_types(types, max_typed_dict_size)` continues accepting an iterable of explicit annotations, including sets and lists, and reduces them according to the preserved shrinking behavior.
- Keep `DEFAULT_REWRITER` and `NoOpRewriter` available with their existing explicit-annotation behavior. The runtime collection change does not make parameterized annotations invalid inputs.

**Tracing**

- `CallTrace(func, arg_types, return_type=None, yield_type=None)` retains the public fields `func`, `arg_types`, `return_type`, and `yield_type`. `arg_types` maps parameter names to annotations. Equality compares the represented callable and collected annotations; hashing remains compatible with equality so equal traces deduplicate in sets. `funcname` is `func.__module__ + "." + func.__qualname__`.
- A trace from an invocation that raises retains its argument annotations and leaves `return_type` as `None`, rather than the `type(None)` annotation used for a normal return of `None`. A nongenerator leaves `yield_type=None`. Generator traces aggregate yielded types and preserve final return information; yielding the value `None` is distinct from having no yield annotation.
- `CallTraceLogger` remains an abstract base class with abstract `log(trace)` and a default no-op `flush()`.
- `trace_calls(logger, max_typed_dict_size, code_filter=None, sample_rate=None)` remains a context manager using Python profiling to collect calls and returns. The filter receives a code object and controls eligibility independently of sampling. `None` and `1` collect every eligible invocation; larger positive integer rates apply the restored independent sampling. A completed selected invocation is logged once with its callable and collected annotations. Exiting restores the preceding profiling function and flushes the logger.
- `monkeytype.trace(config=None)` remains the convenience wrapper using the configuration’s `trace_logger()`, `code_filter()`, `sample_rate()`, and `max_typed_dict_size()`.

**Encoding and storage**

- `type_to_json(typ)` returns a string, and `type_from_json(s)` reconstructs the encoded annotation. Preserve malformed-input failures through the applicable `ValueError`, `KeyError`, or `MonkeyTypeError` boundary. No additional invalid-input contract is introduced.
- `CallTraceRow.from_trace(trace)` produces a row with module, qualified name, and encoded annotations; `row.to_trace()` reconstructs the trace with its callable identity and annotations intact.
- `CallTraceStore` retains abstract `add(traces)` and `filter(module, qualname_prefix=None, limit=2000)`. Filtering returns `CallTraceThunk` objects exposing `to_trace()`.
- `SQLiteStore(conn)` remains SQLite-backed, and `create_call_trace_table(conn)` sets up its schema. Keep duplicate elimination, LIKE-based qualified-name-prefix matching, and `list_modules()` ordered by recency.
- `CallTraceStoreLogger(store)` buffers eligible traces and writes them on `flush()`, excluding functions from `__main__`. Delivery and cleanup are observable through logging and storage operations; no particular private buffer attribute is required.

**Stub generation**

- `build_module_stubs_from_traces(traces, max_typed_dict_size, existing_annotation_strategy, rewriter)` continues grouping traces by function, shrinking annotations, applying the rewriter, and returning a mapping from module names to `ModuleStub` objects. `ModuleStub.render()` returns full stub text, including imports, function stubs, and class stubs.
- Keep `ExistingAnnotationStrategy.REPLICATE`, `.IGNORE`, and `.OMIT` with the behavior described above.
- `FunctionDefinition.from_callable(func)` continues introspecting callables, and `build_module_stubs(entries)` builds stubs from definitions.
- `FunctionStub(name, signature, kind, strip_modules=None, is_async=False)` continues rendering function stubs. Keep `FunctionKind.MODULE`, `.CLASS`, `.INSTANCE`, `.STATIC`, and `.PROPERTY`, and classification through `FunctionKind.from_callable(func)`.
- Instance-method and property receivers render without a `self` annotation; classmethod receivers render without a `cls` annotation. Other parameters and the return retain their annotations. Class, static, and property methods receive their respective `@classmethod`, `@staticmethod`, and `@property` decorator lines. Instance and module functions receive no method-kind decorator. Async callables render with `async def`.
- `ClassStub(name, function_stubs)` renders methods sorted by name and indented inside the class. `render_annotation(anno)` retains existing annotation rendering, including `NoneType` as `None` and external types by bare name with the necessary from-import.
- `StubIndexBuilder(module_re, max_typed_dict_size)` remains a trace logger that filters by regex matching against the full `funcname`, not merely the module name. `get_stubs()` retrieves its stub mapping.

**Configuration, CLI, and supporting interfaces**

- `Config` retains abstract `trace_store()` and the existing `trace_logger()`, `code_filter()`, `sample_rate()`, `type_rewriter()`, `max_typed_dict_size()`, `query_limit()`, and `cli_context(command)` hooks.
- `DefaultConfig` uses the SQLite database selected by `MT_DB_PATH`, defaulting to `monkeytype.sqlite3`, together with `default_code_filter` and `DEFAULT_REWRITER`.
- `python -m monkeytype` retains `run <script>`, `stub <module>`, `apply <module>`, and `list-modules`. These workflows continue composing tracing, persistence, retrieval, stub generation, and source annotation application.
- Keep `MoveImportsToTypeCheckingBlockVisitor` importable from `monkeytype.type_checking_imports_transformer`. Given newly introduced annotation imports, it adds the `TYPE_CHECKING` import, moves those imports into the guarded block, and removes them from module top level while leaving other content unchanged. This remains the mechanism used by `apply --pep_563`.
- Preserve the public exception hierarchy `MonkeyTypeError`, `NameLookupError`, and `InvalidTypeError`, and the existing utility entry points `get_name_in_module` and `pascal_case`.
