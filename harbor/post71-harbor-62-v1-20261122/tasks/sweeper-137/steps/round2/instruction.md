## Task Description
Simplify pgweb’s Rows experience to ordinary table browsing by retiring the point-and-click tools that construct row predicates and column-analysis queries. Users should enter filtering, distinct-value, grouped-frequency, and aggregate queries explicitly in the SQL editor instead.

This is a browser-visible capability retirement, not a SQL security change. Keep table selection, result grids, retained context menus, manual query execution, and adjacent inspection views working. In particular, preserve correct Indexes inspection for primary-key indexes and unique indexes whose names contain dots.

## Requirement Changes
Remove these assisted workflows from the visible interface:

- The Rows Search form, including its filtering-column selector, comparison or predicate selector, filter-value input, Apply action, and reset-filter action.
- “Filter Rows By Value” from populated result-cell context menus, both in Rows browsing and in results produced through Run Query.
- “Unique Values”, “Unique Values + Counts”, and “Numeric stats (min/max/avg)” from browsed column-header context menus.

Retire the capabilities rather than merely renaming their captions or relocating their controls. The Rows workspace must not offer a replacement predicate builder, cell-value filtering action, distinct-value action, grouped-frequency action, or numeric-column profiling action under purpose-equivalent wording. A simplified input-and-action workflow that still constructs row predicates remains within the retirement scope.

Selecting an ordinary populated table through the object browser and opening Rows must immediately display its unfiltered contents, subject to the applicable row limit and pagination. Browsing must not depend on interaction with a retired control or require another browsing action to obtain the correct initial contents.

Keep the actual context menus available. Removing an entire menu is not an acceptable substitute for removing its retired actions. Browsed column-header menus must retain “Copy Column Name”; populated cell menus in both browsing and manually executed query results must retain “Display Value” and “Copy Value”. Additional nonretired actions are permitted.

The retirement is purpose-specific. Sidebar object search, database search, row-limit controls, unrelated column pickers, and unrelated query-execution count or statistics actions remain permitted. Generic words such as Search, Apply, Reset, count, or statistics are not forbidden outside the retired workflows. No particular HTML tag, CSS class, or menu-entry markup is reserved by this change.

## Features to Preserve
Keep the existing styled application, pgweb branding and assets, and usable object-browser navigation for selecting tables and reaching Rows, Query, Structure, Indexes, and Constraints.

Preserve these browsing and menu behaviors:

- Ordinary Rows browsing displays complete table contents across the applicable pages. A small table that fits within the selected limit shows all its rows, including rows with nullable text values.
- Clicking a browsed integer-column header initially sorts ascending. Subsequent clicks alternate descending and ascending, changing the actual displayed row order rather than only the sort indicator.
- The visible row-limit prompt remains usable. Changing the limit while on a later page returns browsing to the first page, updating both the displayed contents and page indicator. Whether that change retains or clears an established sort is unspecified.
- With a unique integer-key sort established, next and previous navigation retain the ordering and display the corresponding page contents and indicators. Forward traversal covers the table without missing or duplicating rows; backward traversal returns to the preceding contents.
- “Display Value” opens the Cell Content modal containing the selected ordinary text cell’s content, both from Rows and from populated manually executed query results. The modal’s close control dismisses it.
- “Copy Column Name” remains visible and enabled in browsed header menus. “Copy Value” remains visible and enabled in populated Rows and query-result cell menus. Clipboard contents are outside this task’s scope.

The Query editor and Run Query must remain usable for explicit WHERE filtering, DISTINCT projection, grouped counts, and numeric count, minimum, maximum, and average queries. Display complete results, including applicable NULL values and groups. Honor explicit ordering by descending grouped frequency. DISTINCT results require no ordering unless requested by the entered SQL, and numeric aggregates require no particular PostgreSQL decimal text formatting.

Structure must continue to show an ordinary table’s declared column names and types, including integer and text columns. Constraints must show its declared primary-key definition without depending on a particular automatically generated constraint name or fixed metadata-column positions.

Indexes must continue to list primary-key indexes and unique indexes with dots in their names, together with their sizes and definitions. Display meaningful positive sizes for ordinary populated indexes without requiring a particular unit vocabulary or fixed size. Each definition must identify the corresponding index, table, and indexed column, retaining its unique-index semantics. A dotted unique-index name must not cause its row to be omitted or the view to fail.

## API Contract
The changed public contract is the visible browser interface. Opening a supported populated cell menu must expose the retained display and copy actions without cell-driven filtering. Opening a browsed text, repeated-value, or numeric column-header menu must expose the retained column-name copy action without the retired profiling capabilities.

Support for query-result header menus or other previously unsupported contexts is not required. Additional nonretired support in those contexts is permitted.

Preserve the existing API boundaries for row retrieval and explicit query execution. No HTTP endpoint retirement, new rejection response, new error type, result serialization change, or backend default change is required. Do not implement the retirement as a ban on WHERE, DISTINCT, GROUP BY, COUNT, MIN, MAX, or AVG. Existing connection permissions and configured read-only behavior remain unchanged; this task must not independently make the connection read-only or introduce new SQL-language restrictions.

There is no requirement to delete particular JavaScript functions, Go handlers, routes, imports, storage keys, or inactive internal representations. Internal cleanup is permitted, but the required outcome is removal of the specified visible assistance while preserving the browsing, menus, manual-query workflows, and inspection behavior described above. This task introduces no broader guarantees for unrelated connection, export, history, backend, or SQL error-handling behavior.
