## Task Description

Retire ABS's built-in `tsv` table-export capability while retaining general-purpose data and string operations and the existing module-loading and script-invocation APIs. Applications should construct exports explicitly rather than rely on automatic table serialization.

Work within the supplied ABS runtime. Do not replace the evaluator, revert the module-loader improvements, repair the production baseline, or substitute an ancestry checkout. Preserve general function-call, receiver-call, array, hash, and string support. Internal helper names, internal signatures, registry representation, file layout, and unused-import cleanup are not contractual.

## Requirement Changes

Both `tsv(rows, ...)` and `rows.tsv(...)` must reject formerly supported exports with an ordinary ABS runtime evaluation error instead of returning an export string. Retirement includes positional rows, object rows, delimiter and header options, inferred schemas, column projection, and CSV escaping. Do not introduce a replacement exporter or a new public exception API.

Former call shapes remain valid language syntax. Statements preceding a retired call must execute normally, and the failing call must stop subsequent evaluation. Noninteractive scripts use the existing runtime-error exit status of `99`. Embedding applications must receive the ordinary interpreter error result rather than be terminated directly by exporter dispatch. Diagnostic wording and diagnostic stream are unrestricted.

## Features to Preserve

Preserve both function and receiver APIs for explicit-glue array joining, string splitting with an explicit single-character separator, JSON-object decoding with ordinary numeric field access, and formatting with string arguments. Successful retained operations remain printable through `echo`. These boundaries introduce no CSV parser, broader JSON-conformance requirement, expanded separator semantics, or additional defaults, conversions, or error-handling guarantees.

Preserve `require` and `source`, including their distinct environment behavior, source reevaluation, and require caching. The resolution and search-path rules in the remainder of this paragraph apply to `require`; no additional source path-selection or module-path exclusion promise is introduced. Equivalent module paths reuse one cache entry. Bare module names with no path separator or extension resolve through `name/index.abs`. The executing environment's base directory precedes `ABS_MODULE_PATH` directories, and search directories retain listed precedence. Preserve quoted entries, directories containing spaces, base-relative entries, canonical normalization, and first-seen deduplication of equivalent directories.

Runtime ABS module configuration takes precedence over OS configuration, with OS fallback. Runtime debug disablement overrides OS enablement. Enabled traces describe resolution, loading, and cache-hit events on the active environment's stderr. Trace labels and formatting remain implementation-defined.

Preserve script-mode `--module-path`, `--module-debug`, OS configuration, script paths following `--`, and script detection after unknown flags. This retirement introduces no CLI options or changes to existing option defaults.

When module debugging is enabled, preserve reporting of actual resolution, module loading, and cache-hit events to the runtime environment’s error stream. Equivalent diagnostic wording, grouping, and delivery timing are accepted. A failed require ends the current evaluation before later statements produce effects; diagnostics may contain arbitrary explanatory text.

## API Contract

Keep the zero-argument module-cache APIs. `require_cache_info()` exposes numeric `hits`, `misses`, `size`, and `inflight` fields; `inflight` denotes modules currently in the active load stack, including during module execution. `require_cache_keys()` exposes sorted canonical absolute filesystem keys with normalized path separators. `reset_require_cache()` clears cached modules, hit and miss counters, and active loader state, leaving empty keys and zero-valued statistics.

Cyclic imports continue to produce an ABS error whose message begins with `cyclic module import detected:` and includes participating paths in load order.

Preserve the public Go entrypoint `func BeginRepl(args []string, version string)`. Arguments remain full command arguments, including the program name at index zero.