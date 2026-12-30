## Task Description
Update `import_tracker`, a standard-library-only Python library that inspects third-party dependencies by importing modules and analyzing their bytecode. Implement the command-line dependency-inspection interface deferred from the earlier stage, and retire automatic generation of packaging requirements. These are separate changes: the CLI must continue to use dependency inspection without relying on packaging generation.

Keep the library’s tracking and lazy-import APIs operational. The environment is offline; required build tools and fixture dependencies are already installed. Do not fetch or install additional dependencies. Preserve editable installation with `pip install -e .` when `RELEASE_VERSION` is set to an arbitrary version value. The package must retain zero runtime dependencies.

## Requirement Changes
Automatic inference of `install_requires` and `extras_require` is retired. Consumers must declare these explicitly rather than derive them from runtime imports and installed distributions.

Keep `from import_tracker import setup_tools` working, and retain a callable `setup_tools.parse_requirements` as a migration boundary. Calling it must raise built-in `NotImplementedError` with exactly this message:

`setup_tools.parse_requirements has been retired; supply install_requires and extras_require explicitly.`

It must not return a requirements tuple. Retirement applies to the entire generation operation, including automatic or selected extras, common-dependency allocation, distribution-name matching, and optional-dependency retention. None of its former options may reactivate generation.

Retirement rejection takes precedence over requirements-type validation and requirements-file lookup. List input, readable requirements-file paths, nonexistent paths, and dictionary input must therefore produce the retirement error rather than former validation or file errors. Reject without importing or executing the requested target library; the call must not trigger that library’s import-time side effects. This is an observable boundary, not a restriction on private helper calls or effect-free internal computation.

Add the deferred CLI through both `python -m import_tracker` and an importable `main()` in `import_tracker.__main__`. It must expose dependency inspection, including relative targets, submodule selection, metadata flags, full-depth traversal, JSON formatting, and logging configuration. Packaging retirement must not disable or alter these inspection capabilities.

## Features to Preserve
Preserve `track_module` and `lazy_import_errors` as top-level exports alongside `setup_tools`.

Dependency inspection must continue to:

- Resolve absolute targets and relative targets against `package_name`; exclude standard-library imports and `import_tracker` itself. Skip unresolved imports, including missing imports guarded by try/except.
- Follow imports within the target’s root package, collecting dependencies reachable through those internal imports. Stop at third-party boundaries by default; `full_depth=True` also follows third-party imports.
- Always include the queried module. Submodule selection changes which additional modules appear, not whether internal imports contribute dependencies. Discover eligible on-disk children even when the package initializer does not import them; merely discovering a child must not add its dependencies to the root’s own result.
- Preserve direct/transitive classification, optional status, and import-stack information independently of packaging generation.

Preserve lazy import errors. Missing imports originating from the enabling package bind to proxies instead of immediately raising `ModuleNotFoundError`; imports from other packages retain normal behavior. Attribute chaining returns proxies. Ordinary meaningful use raises the deferred error, including calls, indexing, iteration, containment, arithmetic, bitwise inversion, negation, comparisons, and conversions or operations such as `str`, `int`, `float`, `abs`, `hash`, and `next`.

Retain the import-time exceptions supporting missing decorators and proxy base classes. Equality and hashing use identity only during import-time processing, not for ordinary subsequent use. Subclass definition remains possible even after the enabling context exits, but instantiating that subclass raises the deferred error.

Context exit stops intercepting new imports without invalidating existing proxies. Those proxies continue raising on meaningful use, including calls, equality, comparison, and hashing. Nested contexts retain per-proxy scope: a proxy created in an inner context loses its import-time exemptions when that context exits, even while an outer context remains active; outer-context proxies retain their own scope. The base-class exception survives context exit.

Preserve context-manager use and plain-function enabling of lazy errors, mutually exclusive customization callbacks, custom-message fallback, and extras installation hints.

## API Contract
`track_module(module_name, package_name=None, submodules=False, track_import_stack=False, full_depth=False, detect_transitive=False, show_optional=False)` retains its documented calling parameters and defaults.

With no metadata flags, return a dictionary mapping fully qualified module names to sorted dependency-name lists. With any metadata flag enabled, return module-to-dependency-to-information dictionaries containing the requested fields:

- `type`: `direct` when any import path has length one; otherwise `transitive`.
- `stack`: lists of fully qualified module names, ordered from the importing module through the queried module. A direct import has a single-element chain containing that module.
- `optional`: true only when every import path to the dependency passes through a try/except block.

For `submodules`, `False` or an empty list adds no children, `True` adds all target submodules, and a nonempty list adds only the selected fully qualified submodules. The target remains present in every case.

`lazy_import_errors(*, get_extras_modules=None, make_error_message=None)` retains its keyword-only options. Supplying both callbacks raises `TypeError`. `make_error_message` receives the missing module name; returning `None` falls back to `No module named '<name>'`. `get_extras_modules` returns a set of extras-module names and enables an applicable `pip install <root_package>[<extras_module>]` hint.

The retired `parse_requirements` callable must still accept `requirements`, `library_name`, optional `extras_modules`, `full_depth`, `keep_optional`, and additional keyword arguments. Calls providing only the two required arguments must reach the retirement error. Explicit options, including boolean or module-to-dependency mapping forms of `keep_optional`, must also reach that error. No exact reflection signature, annotations, private helper, cache, or internal alias is required.

The CLI must support:

- `--name` / `-n`: required target module.
- `--package` / `-p`: package for relative target resolution; omitted by default.
- `--submodules` / `-s`: omitted means target only; present without values means all submodules; supplied values select those submodules.
- `--detect_transitive` / `-d`, `--show_optional` / `-o`, `--track_import_stack` / `-t`, and `--full_depth` / `-f`: enable the corresponding tracking options; disabled by default.
- `--indent` / `-i`: integer JSON indentation, with no indentation by default.
- `--log_level` / `-l`: logging level, defaulting to `warning`.

Print the tracking result to stdout using `json.dumps` with the selected indentation, followed by a newline. CLI metadata and dependency results must have the same semantics as the library API. Define `main()` in `import_tracker/__main__.py` and invoke it when that module is executed as the program entry point.
