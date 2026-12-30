## Task Description

Retire automatic recovery when leaving `computedfields.models.not_computed` scopes. Maintenance and import workloads must be able to suppress automatic computed-field synchronization without triggering calculations or repair writes when a scope ends.

Keep `not_computed(recover=True)` accepted for compatibility, but make it suppression-only. This change removes automatic context-exit replay, not ordinary computed-field calculation, relation propagation, or explicit synchronization outside suppression. Preserve the existing Django application's public interfaces and behavior except for this retirement.

## Requirement Changes

`not_computed()` continues to default to `recover=False`. Calls without an argument and calls with either boolean value must enter and leave successful suppression scopes normally. All supported forms suppress automatic calculation itself, rather than calculating values and discarding the results.

Suppressed changes must not be replayed at exit. Source writes and relationship mutations persist, while affected stored computed values remain at their pre-scope values immediately after exit. This applies to:

- Saved local dependency chains, including computed fields depending on other local computed fields.
- Reverse-foreign-key contributor creation and deletion, leaving parent aggregates and counts unchanged.
- Many-to-many additions, preserving link visibility from both sides without repairing either endpoint's computed values.
- Ordinary upstream saves affecting forward multi-hop dependencies.
- Ordinary child-instance foreign-key reassignment, preserving the new relationship while leaving both old and new parents' aggregates and counts unchanged.

For these successful operations, context exit itself must invoke no affected compute functions and issue no database `INSERT`, `UPDATE`, `DELETE`, or `REPLACE` statements. This restriction concerns the exit interval, not source mutations inside the block or later synchronization. It applies regardless of statement formatting; no exact read-query count is required.

Nesting retains its suppression lifetime. Leaving an inner scope must not restore automatic updates while an outer scope remains active, and subsequent contributing mutations inside that outer scope remain suppressed. Neither inner nor outer exit repairs suppressed changes, including when both request `recover=True`.

After outermost exit, ordinary automatic propagation resumes. A later contributing save can recompute an aggregate using all current contributors, including changes made during suppression. That later synchronization is distinct from the removed exit recovery.

## Features to Preserve

Preserve ordinary local calculation on save, dependency-respecting calculation order, `update_fields` expansion, and dependency-aware propagation that excludes unrelated source-field changes. Retain forward and reverse foreign-key dependencies, multi-hop paths, nullable-relation fallback, forward and reverse one-to-one dependencies, and many-to-many updates on both endpoints after `add`, `remove`, `set`, `clear`, and relevant field edits. Preserve abstract inheritance, multi-table children depending on inherited computed fields, and proxy-model recognition and propagation.

Both `@computed` and declarative `ComputedField` continue to create concrete, non-editable model fields. With `default_on_create=True`, new and pk-less cloned instances use the inner field's default without invoking the compute function; subsequent updates compute normally. Direct `save(skip_computedfields=True)` skips local calculation while allowing source persistence, and a later ordinary save calculates normally.

Preserve non-destructive `compute(instance, fieldname)` previews, including chained previews: return the prospective value while restoring intermediate computed attributes and leaving stored data unchanged. Preserve `@precomputed` calculation before a custom save body, ordinary post-body calculation by default, and `skip_after=True` retaining the pre-body computed value despite later source edits. Invalid multi-positional decorator usage raises `ResolverException`.

Computed foreign keys retain the referenced database row on reload and ordinary configured cascade behavior. Row identity does not require reuse of the same Python object.

Repeated public `load_maps()` calls with unchanged registered declarations must leave calculation order, partial saves, and dependency graphs healthy. All genuine original-task obligations remain authoritative; this Flip does not add a separate startup-lifecycle preservation enumeration.

Preserve declared query optimizations and complete aggregate results across multiple target-query batches, including prefetched aggregation. Preserve admin helper querysets and the management detection, repair, and recheck workflow.

## API Contract

The context-manager boundary remains `computedfields.models.not_computed(recover=False)`. All three supported boolean call forms are suppression-only. No particular context-object identity, private bookkeeping representation, recovery helper, or internal import alias is required. This change introduces no additional guarantees for explicit synchronization inside suppression, exceptional exit, or invalid context-manager argument forms.

Outside suppression, retain `update_dependent(instance_or_queryset, model=None, update_fields=None, old=None)` and `preupdate_dependent(instance_or_queryset, model=None, update_fields=None)`. The former repairs dependent values after bulk operations, with `update_fields` narrowing changed sources. The latter returns an opaque `Mapping` captured before foreign-key reassignment; passing it unchanged as `old=` afterward repairs both old and new dependents. No exact return value is prescribed for `update_dependent`, and no capture layout is required.

Retain these public boundaries:

- `has_computedfields` and `is_computedfield` return booleans; `get_computedfields` returns an iterable of computed-field names. Models declaring no computed fields are not reported as having them. `get_contributing_fks()` returns a mapping from contributing models to sets of local foreign-key names.
- Resolver optimization accessors return a set for `get_select_related`, a list for `get_prefetch_related`, and an integer for `get_querysize`. Preserve aggregation of declared lookups. `get_querysize(model)` returns the minimum of declared per-field query sizes and the global default `COMPUTEDFIELDS_QUERYSIZE`, including when every declared size exceeds that default. Retain lower per-field minima and the unconfigured default fallback of `10000`. Optional selected-field and override arguments are not additional Flip preservation promises. `get_local_mro` returns a dependency-ordered list.
- `get_graphs()` returns `(intermodel_graph, model_graph_mapping, union_graph)`. Preserve `Graph`, interned `Node` and `Edge` construction, current-edge `is_cyclefree`, and path linearization. Cyclic paths raise `CycleEdgeException` or `CycleNodeException`, respectively, both deriving from `CycleException`, which derives from `ComputedFieldsException`. With recursion disallowed, startup rejects local and intermodel computed-field cycles; mutual model relationships alone are not cycles.
- Ordinary tree updates remain bracketed by `resolver_start` and `resolver_exit`. `resolver_update` delivers `sender`, the model class, a set of updated computed-field names, and a list of updated primary keys within that bracket. Do not prescribe sender identity or require all changed fields in one event.

`ComputedFieldsAdminModel` and `ContributingModelsModel` retain their computed-model and contributing-foreign-key content-type querysets. `updatedata` repairs selected stored values; `checkdata` raises Django `CommandError` for desynchronized selected data and succeeds after repair. `showdependencies` reports concrete source fields and contributing foreign-key fields with lowercased target model names, without imposing output ordering.
