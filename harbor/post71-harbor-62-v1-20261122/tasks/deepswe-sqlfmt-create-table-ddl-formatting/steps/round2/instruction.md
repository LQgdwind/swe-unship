## Task Description

Retire structured CREATE TABLE metadata extraction from sqlfmt while keeping its DDL formatting support and independently usable DDL value objects. sqlfmt should remain a formatter rather than a schema-inspection library; applications needing extracted schema metadata should use a dedicated SQL parser.

The change is limited to the metadata-producing operation exposed by `sqlfmt.ddl.parse_ddl_table`. Keep that entry point importable and callable, but return the existing no-metadata sentinel, `None`, for valid parsed CREATE TABLE inputs in its formerly supported domain. Do not remove the `sqlfmt.ddl` module or revert CREATE TABLE formatting to pass-through behavior.

## Requirement Changes

`parse_ddl_table` must no longer produce a `DdlTable` from parsed SQL. Valid parsed CREATE TABLE column-list statements now return `None`, whether their parsed representation comes from multiline SQL, already-formatted SQL, or raw single-line SQL that has not first been formatted.

This retirement covers the complete structured extraction operation, including table identity, column definitions, type metadata, inline-constraint classification, and table-constraint metadata. The sentinel behavior applies equally when the statement contains parameterized or nested types, inline constraints, ordinary table constraints, bare CHECK clauses, or named CONSTRAINT wrappers. These constructs remain valid formatting inputs; their presence must not cause the retained callable to resume metadata production or raise a new rejection exception.

Do not transfer this removal into SQL lexing or formatting. In particular, removing parser-produced column classifications does not remove the equivalent views on directly constructed `DdlTable` values. Removing reconstructed type metadata does not remove the `DdlColumn.type_name` field or change SQL type formatting.

No broader input types, invalid-input behavior, new exception family, or exact error-message contract are introduced by this change.

## Features to Preserve

Preserve existing CREATE TABLE formatting and its stable, idempotent output for supported column-list statements:

- Keep the opening parenthesis on the CREATE TABLE header after the table name. Place each column and each table-level constraint on its own indented line, even when several definitions would fit together. Preserve comma separation, with no trailing comma on the final body item.
- Keep the body-closing parenthesis on its own unindented line and the terminating semicolon on its own unindented line. Neither may be merged into adjacent body definitions or post-body clauses.
- Lowercase DDL keywords and type names. Keep short array and nested struct type expressions intact with their column; commas inside nested types must not become column separators.
- Retain existing parenthesized-expression spacing: type parameters, function calls, and referenced-table argument lists remain attached to their preceding names, with a single space after internal commas. CHECK retains a space before its opening parenthesis.
- Keep inline constraints with their columns, including NOT NULL, DEFAULT expressions and function calls, REFERENCES, and supported named inline constraints. Do not drop constraint text.
- Keep PRIMARY KEY, FOREIGN KEY, UNIQUE, bare CHECK, and named table constraints on separate indented lines. Preserve complete short argument lists on those lines and existing keyword-to-parenthesis spacing.
- Continue supporting CREATE TABLE IF NOT EXISTS. Keep PARTITION BY, CLUSTER BY, and OPTIONS as separate unindented post-body clauses, with complete short expressions on their respective lines.

Retain existing line-length handling for ordinary short definitions. Column definitions and post-body expressions that already exceed the limit in their minimal form must not be truncated or rejected merely for their length. Long post-body clause keywords remain at depth zero.

Preserve the existing CREATE TABLE AS SELECT and CREATE TABLE LIKE pass-through cases unchanged. Other DDL variants remain outside this task’s scope. Preserve adjacent SELECT, CTE, comparison-operator, INSERT, UPDATE, DELETE, compound-type, window-function, and Jinja formatting behavior. Supported DDL formatting must continue to pass the existing token-equivalence safety checks.

Keep `DdlColumn`, `DdlTableConstraint`, and `DdlTable` usable through direct construction, independently of the retired extraction function. Their equality remains value-based on their public fields, not source positions or internal tracking state.

## API Contract

`sqlfmt.ddl.parse_ddl_table(lines) -> Optional[DdlTable]` remains available. Its input boundary remains a valid parsed `List[Line]`, such as the lines returned by `Mode().dialect.initialize_analyzer(mode.line_length).parse_query(source_string=source).lines`. Formerly supported CREATE TABLE column-list inputs now return `None`, not metadata or an exception. Existing parsed SELECT input continues to return `None`.

`sqlfmt.api.format_string(source_string: str, mode: Mode) -> str` retains its formatting interface, existing error behavior, and the preservation boundaries above. This task does not add bytes support or change mode semantics.

Retain these value-object calls and operations:

- `DdlColumn(name, type_name, has_inline_constraint=False)` exposes the supplied name, type expression, and flag. Its string representation contains the literal `<+constraint>` when the flag is true and excludes that marker when false; no additional exact rendering format is required.
- `DdlTableConstraint(keyword)` exposes its supplied keyword and supports public-field value equality. No additional constructor normalization behavior is introduced.
- `DdlTable(table_name, columns, table_constraints=[])` supports omitting table constraints, yielding an empty collection. It exposes the supplied public values. `column_count` and `constraint_count` report collection lengths; `constrained_columns` and `unconstrained_columns` return the corresponding columns according to their flags, preserving their order in `columns`.

Equal public field values compare equal, while differing public field values distinguish these values. No new requirements are imposed on hashing, serialization, mutability, dataclass configuration, source-position storage, helper methods, or signature annotations.
