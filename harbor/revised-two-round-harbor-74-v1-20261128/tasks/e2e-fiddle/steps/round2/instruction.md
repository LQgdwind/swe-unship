## Task Description

Extend the existing Fiddle library with decorated, per-call default factories, and retire class-based bulk selection through `fiddle.selectors.select`. Fiddle represents deferred calls as configurations that can be inspected, edited, tagged, copied, and built into Python objects.

The initial implementation omitted the decorated-default helpers while retaining standalone argument-factory partials and configuration `ArgFactory` support. Implement those delayed helpers now. Separately, remove the supported no-tag class-selection capability so bulk edits do not silently expand when new components or subclasses are introduced. Users can instead edit configurations directly or select explicitly tagged arguments.

Keep the remaining library behavior intact. The restored default-factory functionality must work independently of the retired selector mode.

## Requirement Changes

Implement and publicly export `fiddle.arg_factory.default_factory(factory)` and `fiddle.arg_factory.supply_defaults`. Together they allow a decorated callable to declare factory-backed parameter defaults. Whenever a call leaves such a parameter unset, invoke its zero-argument factory to produce that call's default value. Repeated calls must obtain independently constructed defaults rather than reuse a previously generated mutable value.

Support ordinary and keyword-only parameters, multiple independent factory defaults, and functions that also have required parameters or ordinary defaults. Determine which parameters were explicitly supplied using normal Python argument binding. An explicit positional or keyword argument—including `None`—must be used instead of the corresponding factory, without invoking that factory. Supplying one parameter must not prevent factories for other unset parameters from running.

Decorated callables must remain usable as configuration targets. Repeated builds with an unset factory-backed argument must obtain fresh defaults. Explicit configuration arguments, including values assigned through a tag selector, must bypass the corresponding factories. Such configurations must remain usable after copying, and tag metadata must be retained.

Retire `selectors.select(cfg, SomeClass, ...)` when a class is supplied as the type criterion and no tag is supplied. Raise `NotImplementedError` during the `select` call itself. Do not postpone rejection until iteration, `.set(...)`, or `.get(...)`, return an empty selection, or expose a usable class selection.

This rejection applies whether matching configurations occur at the root or in nested containers, whether the requested class is present or absent, and whether subclass matching is enabled by default, explicitly enabled, or disabled for exact-type matching. Neither `check_nonempty=False` nor `check_nonempty=True` re-enables class selection. In particular, an absent-class request with the nonempty guard enabled must raise `NotImplementedError`, not the former empty-selection `ValueError`.

Rejection must leave configuration arguments unchanged, including nested values and values subsequently produced by building the graph. No particular exception message is required.

## Features to Preserve

Keep `fiddle.selectors` and its `select` entry point importable. Preserve tag-based selection rather than replacing the selector subsystem with an unconditional error. This retirement is limited to no-tag class requests; it does not add contracts for direct construction of selector implementation classes, mixed tag-and-type requests, or effect-free private computation. Do not broaden it to unrelated selector modes.

Preserve these tagging boundaries:

- Tags may be attached to valid parameters that have never been explicitly assigned. Until an override is applied, those parameters continue to build using their callable defaults. Tag-selected replacement must reach matching fields across nested configurations while leaving untagged fields at their existing values or defaults.
- Tag-selected replacement changes values without clearing attached tags. `fdl.get_tags` and `tagging.list_tags` must continue to report the metadata.
- Tagged values carrying multiple tags retain their defaults before replacement and all their tags afterward. They remain assignable through the applicable tagging APIs.
- An empty tag selection with `check_nonempty=True` raises `ValueError`. With `check_nonempty=False`, an empty selection is allowed and replacement is a no-op.
- `fdl.set_tagged` retains its independent inheritance-aware behavior: selecting a parent tag also assigns arguments carrying child tags, while retaining the actual attached child tags. This does not introduce a new tag-selector inheritance requirement.

Preserve direct configuration construction and editing, callable argument handling, inspection and mutation helpers, nested building, shared-node behavior, and existing error reporting. Keep `Partial`, configuration `ArgFactory`, and standalone `arg_factory.partial` active; they were neither delayed nor retired. Standalone factory-bound arguments must continue to refresh per call and respect explicit overrides.

Copying, tagging, and building must continue to compose: tag edits remain effective in copied configurations, unrelated arguments retain their values, and copy-specific overrides do not alter the base configuration. Preserve the existing shallow- and deep-copy semantics.

All other original library duties remain required, including diffing, argument history, default materialization, printing, JSON serialization with sharing preservation, and code generation. Restoring decorated defaults must not break their consumers or other code-generation behavior. The environment remains offline; use the installed dependencies without downloads or package installation.

## API Contract

- `arg_factory.default_factory(factory)` supplies a factory-backed default declaration for a parameter of a callable decorated with `arg_factory.supply_defaults`.
- `arg_factory.supply_defaults(fn)` returns a callable that fills only unset factory-backed parameters on each invocation. Explicit values are forwarded without invoking their factories; ordinary defaults and required arguments retain normal Python binding behavior.
- `fdl.Config(decorated_fn, ...)` and `fdl.build(...)` support these decorated callables. Explicit values supplied through direct configuration edits or tag-selected replacement take precedence over factory defaults, including after `fdl.copy_with(...)`.
- `selectors.select(cfg, SomeClass, match_subclasses=..., check_nonempty=...)`, with no tag, raises `NotImplementedError` immediately and leaves configuration arguments unchanged. Subclass flags and empty-match guards do not bypass retirement.
- `selectors.select(cfg, tag=Tag, match_subclasses=True, check_nonempty=...).replace(value=...)` remains supported for tagged fields, including fields still at callable defaults. Replacement retains tag metadata and preserves unrelated fields. Empty-selection handling follows the retained tag rules above.
- `fdl.set_tagged(cfg, tag=Tag, value=...)`, `fdl.get_tags(cfg, name)`, and `tagging.list_tags(cfg)` retain their existing assignment and metadata behavior.

Maintain the existing public module layout and compatible signatures outside these changes.
