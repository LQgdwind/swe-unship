## Task Description

Update `django_migration_linter` to implement the uniqueness check deferred from round one and retire PostgreSQL index-lock advisories. The first-round implementation deliberately omitted `ADD_UNIQUE`; implement that original schema-compatibility requirement now while preserving the remaining migration-linting functionality.

Index scheduling and lock-duration policy belong in deployment-specific database tooling. Keep PostgreSQL analysis available through the existing public APIs and Django migration pipeline, but stop issuing its index-lock advisories. Do not remove other schema checks, change migration formats, or introduce replacement diagnostics, exceptions, or compatibility switches.

## Requirement Changes

Implement `ADD_UNIQUE` in the base analyser and all backend inheritors. It is a transaction-level error with the message `ADDING unique constraint`. Detect `ALTER TABLE … ADD CONSTRAINT … UNIQUE` and `CREATE UNIQUE INDEX … ON …` on an existing table, unless that same table is created within the same statement list.

The unique-index check must recognize ordinary unquoted, double-quoted, and backtick-quoted table identifiers. The same-table exemption must also work for quoted schema-qualified names, including dots within quoted identifier components. Creating a table in another schema, or one whose name merely extends the target name, must not suppress the finding. An exempt uniqueness addition must not mask a non-exempt addition elsewhere in the statement list, regardless of their order.

Apply this behavior through direct SQL analysis and the existing migration/`RunSQL` paths. Django-generated `CreateModel` and `unique_together` SQL must receive the same new-table exemption, including for quoted schema-qualified tables. Route excluded `ADD_UNIQUE` findings into `ignored`, and retain other schema errors when checks apply together. This schema error is distinct from the index-lock advisories being removed.

Remove the PostgreSQL advisory codes `CREATE_INDEX`, `CREATE_INDEX_EXCLUSIVE`, `DROP_INDEX`, and `REINDEX`. They must no longer appear in errors, ignored findings, or warnings.

Ordinary non-unique index creation, index removal, and index rebuilding must complete without findings when no retained schema check applies. Index creation within a transaction that also alters a table must no longer produce either an ordinary index-lock advisory or an additional transaction-duration advisory. Unrelated incompatible schema changes in that transaction must still be reported.

Configuration must not resurrect a retired advisory:

- Retired codes remain acceptable in `exclude_migration_tests`, but produce no ignored findings.
- Naming a retired code in `warnings_as_errors_tests` cannot manufacture an error after its underlying warning has been removed.
- Existing warning-promotion mechanisms must continue working for warnings from retained checks.

Apply the retirement through `MigrationLinter`, not just direct SQL analysis. An otherwise compatible migration that only adds an ordinary index must be valid even when `CREATE_INDEX` is selected for warning-to-error promotion. It contributes to the total and valid counters, not the erroneous, warning, or ignored counters. Without another erroneous migration, `has_errors` must be the Boolean `False`.

## Features to Preserve

Preserve PostgreSQL's inherited `DROP_TABLE`, `DROP_COLUMN`, `RENAME_TABLE`, `RENAME_COLUMN`, `ALTER_COLUMN`, and `NOT_NULL` checks alongside the restored `ADD_UNIQUE` check. Retain their diagnostic messages and issue metadata. Index SQL must not prevent detection of an unrelated destructive schema operation.

Preserve the transaction-level default handling for `NOT_NULL`, including suppression by a qualifying default and cancellation of that suppression by a later default removal. New-table definitions and `IS NOT NULL` predicates must not become constraint-addition errors.

Concurrent index creation, concurrent index removal, and ordinary index creation on a table created earlier in the statement list remain accepted without findings when no retained check applies. Keep SQLite's rebuild-aware treatment of table renaming, dropping, and non-null constraints, and MySQL's column-modification detection.

Preserve Django migration loading, SQL rendering through `sqlmigrate`, whole-project and app-specific linting, single-migration targeting, application and migration-name filters, initial-migration ignoring, and the `IgnoreMigration` operation. Targeting excludes migrations from processing and counting; filtering records processed migrations as ignored. Retain cache persistence and reuse, cached status reporting, and consistent counters.

Keep the data-migration checks for `RunPython` reversibility, argument naming, historical-model access, and model-variable naming, together with `RunSQL` reversibility and SQL analysis. Preserve exclusion routing and warning promotion for surviving findings.

Keep `lintmigrations` status lines, issue reporting, summary, quiet options, and exit status of 1 when errors remain. Settings-based options remain supported, with explicit command-line options taking precedence. Preserve `makemigrations --lint`, including visible lint results and deletion of erroneous generated migrations by default in non-interactive use.

## API Contract

`django_migration_linter.sql_analyser` must continue exporting `PostgresqlAnalyser`, the other existing analyser classes, `analyse_sql_statements`, and `get_sql_analyser_class`. The package-level `MigrationLinter`, `MessageType`, and `IgnoreMigration` imports remain available. Internal helper names and organization are not contractual.

`analyse_sql_statements(sql_analyser_class, sql_statements, exclude_migration_tests=None)` accepts a list of SQL statement strings and returns a three-tuple of lists in the exact order `(errors, ignored, warnings)`. The default means no exclusions. Findings expose `code`, `message`, `table`, and `column`; transaction-level findings, including `ADD_UNIQUE`, have `table` and `column` set to `None`. Exclusion routes detected retained findings into `ignored` rather than suppressing detection. Retired advisories yield no finding to route. Index operations with no applicable retained finding return three empty lists, not a replacement result or exception.

`get_sql_analyser_class(database_vendor, analyser_string=None)` retains backend detection and explicit overrides. An explicit `analyser_string="postgresql"` takes precedence over a SQLite backend and returns the exported `PostgresqlAnalyser`. Existing SQLite and MySQL selection remains unchanged; unsupported vendors and unknown explicit analyser names continue raising `ValueError`.

`MigrationLinter(path=None, **options)` retains its constructor options. `analyser_string=None` uses the configured database engine; an explicit override controls analysis independently of that engine. `all_warnings_as_errors` defaults to `False`, and `warnings_as_errors_tests` defaults to no selective promotion.

`lint_all_migrations(app_label=None, migration_name=None, git_commit_id=None, migrations_file_path=None)` continues returning `None` and exposing outcomes through counters and `has_errors`. Supplying both an app label and migration name targets only that migration. Preserve processing order by app label and migration name, outcome precedence of errors before warnings before valid, and Boolean `has_errors` reflecting whether `nb_erroneous` is positive. PostgreSQL override must continue working through real migration loading and SQL rendering with a configured SQLite database, without requiring a PostgreSQL server.
