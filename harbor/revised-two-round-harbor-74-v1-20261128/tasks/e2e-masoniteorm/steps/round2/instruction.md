## Task Description

Update `masoniteorm`, the SQL query builder and Active Record-style model library, to complete its delayed write-compilation functionality while retiring the relationship-existence filtering facade.

The round-one implementation omitted UPDATE, increment/decrement, and DELETE compilation. Implement that original functionality now. Separately, applications must express relationship existence filters using explicit query builders with `where_exists` / `where_not_exists` instead of the retired relationship-filtering shortcuts. This retirement does not remove relationship declarations, callable relationship builders, joins, or count projections.

Support SQLite, MySQL, and Postgres. The work concerns SQL compilation in dry mode; no live database server is required. Keep the existing package structure and public import paths. The environment is offline: use the installed dependencies and existing offline setup process without downloading or upgrading packages.

## Requirement Changes

**Retire only the relationship-existence facade.** Keep these `QueryBuilder` methods callable, but make their originally supported relationship-filtering calls raise the built-in `NotImplementedError`:

- `has`
- `doesnt_have`
- `where_has`
- `where_doesnt_have`
- `or_has`
- `or_doesnt_have`
- `or_where_has`

This includes their supported Model class and instance delegation, dotted relationship traversal, multiple-relation forms, and many-to-many relationship filtering. No exact exception message is required. Do not substitute `AttributeError`, silently omit a filter, or return a partially filtered query.

Callback-taking retired methods must reject without executing the supplied callback. An `or_has` rejection on a builder with an existing ordinary WHERE clause must leave its compiled SQL unchanged. These are observable rejection and side-effect boundaries, not a universal ban on effect-free private computation. A private helper may remain or be invoked if these boundaries hold. No additional malformed-input contract or removal boundary is introduced.

**Implement the deferred original write functionality.** These methods must operate independently of the retired relationship filters:

- `update(mapping, dry=True)` returns the same builder, preserves mapping insertion order in SET assignments, and remains chainable with ordinary WHERE clauses added before or after the update call.
- `increment(column, value=1, dry=True)` and `decrement(column, value=1, dry=True)` return compiled SQL strings directly, not builders. The optional `value` argument defaults to 1. Compile the original column-arithmetic form with a quoted scalar amount. Their returned string is the dry-mode result; callers need not set an internal action or recompile the builder after the call.
- `delete(column, scalar, query=True)` adds an equality predicate, including when the scalar is falsy but not `None`, such as zero, an empty string, or `False`.
- `delete(column, values, query=True)` uses an IN predicate when `values` is a list. Existing WHERE predicates and additional delete predicates are AND-joined.
- `delete(query=True)` uses the existing predicates. These query-mode DELETE calls return the same builder for SQL inspection.

Preserve the original write-formatting and binding conventions:

- Ordinary scalar values are single-quoted in SQL, including numeric values.
- A `Raw(...)` UPDATE assignment is emitted verbatim, without additional quoting or a binding.
- `to_qmark()` uses the quoted placeholder `'?'` for bound scalars. UPDATE SET bindings precede WHERE bindings; chained WHERE bindings retain left-to-right order. Integer zero remains a real binding.
- Boolean UPDATE SET values compile inline as quoted `'1'` or `'0'` in both SQL modes, without bindings.
- Restored UPDATE, increment/decrement, and DELETE WHERE predicates compile booleans as quoted `'1'` / `'0'` equality in every dialect. The same rule applies to callback-grouped write predicates, including groups mixing booleans and bound scalars. Builder-returning UPDATE and DELETE preserve this behavior in both SQL modes without boolean bindings. Dry increment/decrement are observed through their returned SQL strings. Do not change existing dialect-specific SELECT Boolean rendering.
- Preserve list formatting: inline IN lists use comma-separated quoted values without added spaces, while qmark IN lists use comma-space-separated quoted placeholders.

Use the original dialect-specific qualification rules:

- SQLite: UPDATE SET columns and UPDATE/DELETE WHERE columns are quoted but not table-qualified.
- MySQL: those columns are table-qualified and use backticks.
- Postgres: UPDATE SET and UPDATE WHERE columns are double-quoted and unqualified; DELETE WHERE columns remain table-qualified.
- INSERT column lists remain unqualified in all three dialects.

## Features to Preserve

All unretired original functionality remains required. Limit the retirement to the seven named relationship-filtering methods; completing the delayed writes must not introduce additional removals.

In particular, preserve:

- Explicit `where_exists`, `where_not_exists`, `or_where_exists`, and `or_where_not_exists` compilation, including supported callback and builder forms, correlated column comparisons, existing-predicate composition, and binding order.
- `where_in` / `where_not_in` subqueries and projected subqueries through the existing selection APIs, including `select_sub`, with their existing SQL and qmark behavior.
- Relationship declarations through `belongs_to`, `has_one`, `has_many`, and `belongs_to_many`, including pivot relationships.
- Direct invocation of a relationship on a model instance. It must still return a builder for the related table without automatically adding the owner's key predicate; subsequent ordinary WHERE clauses compile against that related table.
- `joins(relation)`, which still compiles the relationship's INNER JOIN using the original keys and operand ordering.
- `with_count(relation)`, including its owner-table star projection and correlated count projection aliased as `<related_table>_count`. For many-to-many relationships, retain the pivot-table count, owner correlation, `m_count_reserved` inner alias, and existing binding behavior.
- Fluent SELECT clauses, WHERE variants and grouping, joins, ordering, limits and offsets, aggregation, aliases, raw expressions, and dialect-specific compilation.
- Model table-name inference, attribute handling, serialization, casts, accessors and mutators, and delegation for unretired query methods.
- INSERT, bulk INSERT, and TRUNCATE compilation. Ordinary INSERT preserves mapping order; bulk INSERT sorts columns and aligns each row's values with them.

Retain the original distinction between an implicit bare `SELECT *` and an explicitly selected, table-qualified star. Preserve existing unretired SQL formatting and binding conventions rather than normalizing them as part of this change.

## API Contract

Maintain the existing public imports, including `QueryBuilder` from `masoniteorm.query`, `SQLiteGrammar`, `MySQLGrammar`, and `PostgresGrammar` from `masoniteorm.query.grammars`, `Model` from `masoniteorm.models`, `Raw` from `masoniteorm.expressions`, and the relationship decorators from `masoniteorm.relationships`.

The write calls above describe dry/compile-mode behavior; they do not request new defaults for the `dry` or `query` switches. The arithmetic methods' optional argument is named `value` and defaults to 1. DELETE's column and value arguments may be omitted when using existing predicates.

`to_sql()` returns the compiled SQL string. `to_qmark()` returns the corresponding quoted-placeholder SQL and populates the builder's `_bindings` in SQL order. Preserve literal and raw-expression handling, correlated column references, and binding propagation through explicit subqueries.

The delayed writes must reuse the existing query-expression, WHERE, grammar, and binding behavior where appropriate without reinstating the retired filters. Their dry-mode compilation must not require database execution.

The retirement contract is observable rejection through `NotImplementedError`, callback non-invocation, and the specified `or_has` SQL-preservation boundary. It does not retire explicit subqueries, relationship metadata, joins, count projections, or other unlisted public entry points. Do not alter canonical tests or unrelated original behavior to obtain this change.
