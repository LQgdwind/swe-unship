## Task Description
Update `sqlite_modern_cpp`, the header-only C++17 wrapper around SQLite3, so typed query-result extraction detects storage-class mismatches instead of silently relying on SQLite coercion. Also implement aggregate user-defined functions, which were deferred from the first round.

The motivation is to make schema and type drift visible to callers. An INTEGER result should not silently become a C++ string, numeric TEXT should not silently become a number, and a REAL result should not silently be truncated into an integer.

Keep the existing fluent SQL, positional-binding, and extraction interfaces. Make these changes at the query-result extraction boundary without changing parameter binding, UDF argument conversion, or variant dispatch.

## Requirement Changes
1. Remove automatic cross-storage-class coercion for non-NULL, non-variant query results extracted through `database_binder::operator>>`. Apply the following compatibility rules to bare-value extraction, tuple extraction through `std::tie`, and callback extraction:
   - Integral destinations, including supported signed and unsigned integral types and `bool`, require `SQLITE_INTEGER`.
   - `float` and `double` require `SQLITE_FLOAT`, SQLite's REAL storage class.
   - `std::string` and `std::u16string` require `SQLITE_TEXT`.
   - Supported `std::vector<T,A>` blob destinations require `SQLITE_BLOB`.

   An incompatible non-NULL column must throw the existing `sqlite::errors::mismatch`. This includes INTEGER-to-text, REAL-to-text, TEXT-to-number, REAL-to-integral, INTEGER-to-floating-point, and incompatible blob conversions. Apply the same rule when a selected value was produced by a UDF.

2. Nullable result destinations must not bypass this compatibility boundary. For tuple elements and by-value callback arguments of type `std::optional<T>` or `std::unique_ptr<T>`, check a non-NULL column against the storage class required by `T`. Incompatible columns must throw `sqlite::errors::mismatch`. Preserve compatible values and NULL handling for wrapped integers, strings, and supported vector blobs. Direct bare-wrapper extraction is not a new prerequisite.

3. Implement the original aggregate UDF API, `database::define(name, step_fn, final_fn)`, deferred from round one. The step callable receives a mutable context reference and typed SQL arguments; the final callable receives that context and returns a SQLite-marshallable result. Step and final must actually execute and produce SQL results. Each aggregate invocation or group starts with a freshly default-constructed context, including repeated queries and prepared-statement reset/reuse. Support numeric and string contexts and results using the original UDF marshalling behavior.

   Aggregate input conversion remains distinct from query-result extraction: SQLite's existing UDF argument conversions remain available, while extracting the aggregate's SQL result into an incompatible C++ destination must throw `sqlite::errors::mismatch`.

These changes do not introduce numeric-range checks, text-content validation, blob-layout validation, or a new rule for NULL extraction into non-nullable destinations. Do not extend the removal to parameter binding or UDF arguments. No new error-precedence rule is required when a query violates both cardinality and storage-class compatibility.

## Features to Preserve
- Keep matching-type values working through bare-value, tuple, and callback extraction. This includes integral values, 64-bit integers, `float`, `double`, UTF-8 and UTF-16 strings, and supported vector blobs such as `std::vector<int>`, `std::vector<char>`, and `std::vector<double>`.
- Preserve multi-column tuple extraction and callbacks invoked once per row in SELECT order, with columns expanded into positional arguments. Continue supporting move-only nullable callback arguments by value.
- Preserve nullable extraction through tuples and callbacks. A compatible non-NULL column produces a populated wrapper; a NULL column produces an empty wrapper. Extracting NULL into an already populated tuple destination must clear it.
- Preserve positional parameter binding, including nullable value-or-NULL binding. This removal changes result extraction, not the values sent to SQLite.
- Preserve scalar UDF registration and its original argument conversions, including numeric SQL arguments accepted by string parameters. UDF results are still subject to the new compatibility rule when extracted from a query.
- Leave `std::variant` extraction outside this removal. Continue dispatching alternatives according to the existing SQLite storage-class rules.
- Preserve single-row cardinality errors for bare-value and tuple extraction: zero rows throw `sqlite::errors::no_rows`, and multiple rows throw `sqlite::errors::more_rows`. These remain distinct from storage-class mismatch errors.
- Preserve statement execution state and reuse. Extraction marks the binder as used; `reset()` clears that state and permits new bindings and another extraction. Keep the existing rule that reexecution without an intervening reset throws `sqlite::errors::reexecution`, along with the established `execute()` and increment behavior.
- Preserve the existing schema and DML operations, ordered queries, transactions, exception hierarchy and metadata, configuration and read-only flags, last-insert-rowid behavior, and shared connections. Do not broaden this task into unrelated baseline repairs.
- Keep the library header-only and retain its installation contract. After `/app/setup.sh`, a fresh driver using `#include <sqlite_modern_cpp.h>` must build with `g++ -std=c++17 driver.cpp -lsqlite3 -o driver` and run without a custom include path. Install the primary header and companion headers under `/usr/local/include`; SQLite3 development headers and the system library must be available.

## API Contract
Use the existing public interfaces; no new extraction signature or exception class is required.

- **Bare-value extraction:** `db << sql << parameters >> value` retains its single-result interface. For a non-NULL result and a supported non-variant destination, return the compatible value or throw `sqlite::errors::mismatch` according to the storage-class rules above.
- **Tuple extraction:** `db << sql << parameters >> std::tie(a, b, ...)` consumes one row and applies the compatibility rule to each non-NULL, non-variant destination, including the contained types of nullable tuple elements. Preserve the existing cardinality errors.
- **Callback extraction:** `db << sql << parameters >> callable` invokes the callable once per result row with positional arguments. Apply the same compatibility rule to its non-variant arguments, including nullable arguments passed by value.
- **Nullable results:** In tuple and callback extraction, compatible non-NULL input populates `std::optional<T>` or `std::unique_ptr<T>`, NULL produces an empty wrapper, and incompatible non-NULL input throws `sqlite::errors::mismatch`. Nullable parameter binding remains unchanged.
- **Scalar UDFs:** Preserve `database::define(name, function)` and its existing input marshalling. Selecting a scalar UDF's result does not exempt that result from typed extraction checks.
- **Aggregate UDFs:** Provide `database::define(name, StepFunction&&, FinalFunction&&)`. A typical step has the form `void(Context&, T)`, and final receives the same `Context&` and returns a supported SQLite result type. Allocate a fresh default-constructed context for each aggregate invocation or group, execute step for its input rows, and obtain its result through final. Context state must not leak across groups or repeated invocations. Preserve original UDF input conversions and apply the query-result compatibility rule independently when the caller extracts the result.
- **Binder state:** Retain `used() const`, `reset()`, and the established execution interfaces. For matching tuple extraction, `used()` is false before extraction, true afterward, false after reset, and true after the next extraction; each result must reflect its own bindings.

Keep all unaffected public interfaces and behavior intact. Implement the new rejection boundary without adding an opt-out mode, widening the deletion scope, or changing unrelated conversion semantics.
