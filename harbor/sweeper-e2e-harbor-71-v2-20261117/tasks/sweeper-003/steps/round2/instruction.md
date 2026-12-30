## Task Description

Simplify the default Adminer Editor into a record browser: users discover relevant tables through the database overview, then browse records and open their edit or insert forms without maintaining table-local search expressions. Retire the selected table’s Search form and the filtering contributed by Editor’s search-processing hook, while keeping the overview’s “Search data in tables” operation working.

The change is scoped to the default Editor implementation in `editor/include/adminer.inc.php`. The shared browse page in `adminer/select.inc.php` uses its search hooks, while the overview in `editor/db.inc.php` uses the shared `search_tables()` operation without a selected-table context. Keep these two contexts distinct. Removing filtering must yield normal, usable browse pages—not exceptions, fatal errors, or broken responses.

## Requirement Changes

When a nonempty selected-table context is active, `Adminer::selectSearchPrint()` must emit no table-local Search fieldset or search form controls. This includes both generic column/operator/value controls and dedicated positional search controls. Ordinary records and the remaining browse controls must remain available.

In the same context, `Adminer::selectSearchProcess()` must return an empty search-condition array. This retires interpretation of table-local search input altogether, rather than merely hiding its form. Existing browse bookmarks carrying `where` search entries must remain navigable but must no longer restrict the browse result through this hook. The removal includes named-column and anywhere searches, explicit comparison operators, multiple search entries, and negative-index positional entries. It also applies to bookmarks whose values previously supplied substring or wildcard searches.

Former search bookmarks must not be redirected into another representation that restores the retired filtering. For the same table, explicit ordering, limit, and first-page settings, adding retired table-search parameters must leave the displayed record identities and their order identical to the corresponding unfiltered browse page. A formerly restrictive combination must not produce an empty result merely because those search entries are still present.

Without a selected-table context, overview searching retains its existing behavior. An overview search result may lead to an unfiltered table browse page; filtering that destination is expressly no longer required.

## Features to Preserve

- Keep “Search data in tables” available on the Editor database overview. Submitting a search must produce a usable discovery response with matching-table links where appropriate, without a PHP `TypeError` or fatal response. Do not remove `search_tables()` or disable search globally.
- Direct navigation from the overview to a table must continue to display its ordinary records without requiring an overview search first.
- An existing record’s edit link must still open that record’s table-qualified Edit page, with a visible form, Save control, and the record’s identifying value in a visible form control. Search retirement must not remove the row-identity conditions used by this navigation.
- Where insertion is available, New item must still open the same table’s Insert page with visible data-entry controls and a Save control. This task does not add requirements for insertion defaults or successful writes.
- Sortable text-column headings must retain ascending and descending ordering. The displayed ordering state and visible row order must change consistently; a URL change alone is not sufficient. No particular database collation or initial ordering is prescribed.
- Keep the Limit selector’s 50 and 100 options and the ordinary Select action. Submitting either selection must retain its effective selected value, and selecting 100 must return a usable browse page displaying normal records. This does not require the table to contain 100 records.

## API Contract

Retain the existing public hook signatures:

- `Adminer::selectSearchPrint(array $where, array $columns, array $indexes): void` accepts the browse page’s search conditions, selectable column captions, and indexes. In Editor with a nonempty `$_GET['select']` table context, it emits no table-local search UI.
- `Adminer::selectSearchProcess(array $fields, array $indexes): array` accepts the existing field and index metadata. In that selected-table context, its result is an empty array of search conditions, including for positional search input. It must not throw an exception as a substitute for that result.
- With no selected table, the search processor retains the existing overview-search boundary used by `search_tables()`.

Keep the existing ordering and limit APIs independent of search retirement: `selectOrderProcess(array $fields, array $indexes): array`, `selectLimitPrint(int $limit): void`, and `selectLimitProcess(): int` retain their existing roles.

This is not a removal of search from the full Adminer product, general SQL WHERE generation, database-driver search conversion, or row identifiers used for editing. No particular private helper or internal organization is required, provided these contextual and observable contracts hold.
