## Task Description

Retire typed window-value navigation from Drizzle ORM while preserving ranking, distribution, aggregate window functions, and window specifications. The maintained typed analytics API should no longer produce previous-row, next-row, first-value, last-value, or indexed-value navigation builders. Applications needing those operations can express them explicitly with SQL; this change does not prohibit hand-written navigation SQL or introduce a new raw-SQL API.

Keep `lag`, `lead`, `firstValue`, `lastValue`, and `nthValue` available as callable compatibility exports. Their formerly successful requests must now reject immediately. Limit the removal to this producer family rather than disabling window expressions, frame utilities, dialect rendering, or select-builder window definitions.

## Requirement Changes

The following public calls must synchronously throw an `Error` at helper invocation instead of returning a navigation builder:

- `lag(expression)` and `lag(expression, offset)` for previously supported expressions and non-negative integer offsets, including zero.
- `lead(expression)` and `lead(expression, offset)` under the same boundary.
- `lag(expression, offset, defaultValue)` and `lead(expression, offset, defaultValue)`, including supported zero-offset fallback requests.
- `firstValue(expression)` and `lastValue(expression)` for previously supported expressions.
- `nthValue(expression, position)` for previously supported expressions and positive integer positions.

Rejection must not be deferred until `.over()`, SQL compilation, or query execution. Do not return a replacement builder or silently generate substitute SQL. Package loading and importing these functions must continue to succeed. No exact retirement message, specialized exception class, or particular return-type annotation is required.

Retiring successful `nthValue` production does not retire its required non-positive-position validation. Zero and negative integer positions must still throw errors whose messages contain `nthValue` followed by the received value. No broader invalid-input matrix is introduced by this task.

## Features to Preserve

Preserve the existing public ranking and distribution producers: `rowNumber()`, `rank()`, `denseRank()`, `ntile(buckets)`, `percentRank()`, and `cumeDist()`. Their SQL function names remain `row_number`, `rank`, `dense_rank`, `ntile`, `percent_rank`, and `cume_dist`. Positive bucket counts remain SQL literals rather than bound parameters. Non-positive integer bucket counts must reject with an error message containing `ntile` followed by the received value. Do not introduce a broader ranking-result typing guarantee.

Preserve `windowSum(expression)`, `windowAvg(expression)`, `windowMin(expression)`, `windowMax(expression)`, and `windowCount(expression?)`, including their existing aggregate SQL rendering. Supplying an expression to `windowCount` produces expression-based count; omitting it produces `count(*)`. Preserve the existing nullable numeric SQL type compatibility for PostgreSQL integer-column sum, average, minimum, and maximum expressions, and for no-argument count. This does not require new arbitrary-column generic typing or decoder-storage guarantees.

Retained producers must continue supporting inline and named windows. Preserve empty, partition-only, order-only, and combined partition/order specifications, comma-separated partition expressions, and ascending and descending ordering. With retained aggregates, preserve frame-only specifications, PostgreSQL partition-plus-frame specifications, MySQL order-plus-frame specifications, and combined partition/order/ROWS specifications in PostgreSQL, MySQL, and SQLite. Frame-only ROWS rendering must also remain available in SingleStore and Gel.

Preserve public frame construction through `rows`, `range`, `preceding`, `following`, `unboundedPreceding`, `currentRow`, and `unboundedFollowing`. Supported rendering includes ROWS from unbounded preceding to current row, current row to unbounded following, zero preceding to current row, zero following to unbounded following, and zero preceding to zero following; RANGE retains bounded preceding-to-following and fully unbounded frames. Numeric frame offsets remain literals and do not add bound parameters. Preserve zero-preceding ROWS rendering in MySQL and SingleStore, zero-to-zero ROWS rendering in MySQL, and bounded RANGE and zero-following ROWS rendering in SQLite.

Both frame constructors must continue rejecting reversed boundary-category order with errors referring to `from`. `preceding` and `following` must reject negative and fractional numeric offsets with errors referring to the corresponding helper. No concrete frame container or additional rule for reversed numeric bounds within the same boundary category is prescribed.

## API Contract

The compatibility helpers retain their existing public import availability, including package-root imports. Ranking, distribution, aggregate, and frame helpers remain callable exports; the boundary constants remain defined. Export presence does not imply successful navigation-builder production, and package loading must not itself trigger retirement errors.

Retained builders continue accepting `.over(spec)` and `.over(windowName)` and returning SQL expressions. `WindowSpec` retains optional `partitionBy`, `orderBy`, and `frame` fields using the existing supported expression forms. Inline clauses render in partition/order/frame order and omit absent clauses. An empty inline specification renders `over ()`.

Across PostgreSQL, MySQL, SQLite, SingleStore, and Gel, named references render `OVER` followed by the dialect-quoted identifier without parentheses. Preserve double-quoted identifiers in PostgreSQL, SQLite, and Gel, and backtick-quoted identifiers in MySQL and SingleStore.

Select builders in those dialects retain chainable `.window(name, spec)`, including chaining through `$dynamic()`. Preserve ranking-based named definitions, comma-separated multiple definitions in declaration order, and placement of the `WINDOW` clause before the final query `ORDER BY`. Empty named definitions retain empty parentheses in PostgreSQL and MySQL. PostgreSQL aggregate named definitions retain frame-only, partition-plus-ROWS, and combined partition/order/ROWS specifications; MySQL retains combined partition/order/ROWS aggregate definitions.

PostgreSQL `.window(name, spec)` must continue rejecting empty names with an error containing `non-empty` and whitespace-only names with an error containing `whitespace`. These preservation boundaries do not establish every dialect/specification cross-product or a new malformed-specification acceptance contract.

Keep unrelated existing APIs unchanged. Internal aliases, builder identity, decoder fields, and concrete storage representations are not part of this change’s compatibility contract.
