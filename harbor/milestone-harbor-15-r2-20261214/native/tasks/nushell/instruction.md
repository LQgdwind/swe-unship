## Task Description

Update Nushell’s `query xml` command to simplify its output interface and support bounded nodeset results. Retire the optional node-name metadata projection and add an integer row limit, while preserving XPath 1.0 evaluation, namespace-aware selection, native scalar conversion, and the supported string-value and node-type projections.

The command is implemented in `crates/nu_plugin_query/src/query_xml.rs`. Keep this change focused on its output interface: callers should be able to cap emitted table rows without rewriting their XPath expressions. The limit is not a parsing or XPath evaluation budget.

## Requirement Changes

Remove `--output-names` from `QueryXml`’s public command signature and remove its name-metadata projection and projection-only implementation. Supported nodeset output must no longer include the `local_name`, `namespace`, or `prefixed_name` metadata columns. Update command descriptions, help, and examples so they no longer advertise or use the retired switch.

Normal command invocation with `--output-names` must fail with an unknown-flag error identifying that switch. Direct callers of `execute_xpath_query` that supply an enabled `output-names` flag must receive a `LabeledError`; the helper must not silently ignore it or substitute another projection. No particular wording is required for that helper error.

This retirement does not remove namespace registration, namespace-aware XPath expressions, namespace-axis selection, or node-type inspection. Keep the required string query argument, `--namespaces` with its `-n` alias, `--output-string-value`, and `--output-type`. Preserve the command’s existing string-input boundary and unrelated functionality.

Retain these output semantics, both without a limit and when truncating nodesets:

- With neither retained output switch enabled, each row contains only `string_value`.
- With `--output-string-value` alone, each row contains only `string_value`.
- With `--output-type` alone, each row contains only `type`; there is no implicit `string_value`.
- With both switches, each row contains `string_value` followed by `type`, in that order.

The fixed `string_value` column name must not depend on the XPath expression or its length. Preserve XPath string-value semantics, including descendant text within selected elements and decoded XML entities. Preserve document-order output and empty-list results for empty nodesets when no limit is supplied.

## New Requirements

Add `--limit <int>` as an optional integer-valued named argument, with no short alias. Public command documentation must describe it as a nodeset row cap.

For a nonnegative integer limit, nodeset output must be precisely the corresponding prefix of the rows that would otherwise be returned. Preserve each retained row’s values, selected columns, and column ordering. Apply the cap in document order, including for XPath unions whose operands appear in a different order from the selected nodes in the document.

The boundary behavior is:

- An absent limit leaves the existing result unchanged; there is no default row cap.
- Zero returns an empty list for a nodeset.
- A positive limit smaller than the result size returns that many initial rows.
- A limit equal to or larger than the result size returns every matching row.
- An empty nodeset remains an empty list.
- Valid large integers, through the maximum Nushell integer value, must work as oversized limits without overflow or accidental truncation.

Negative and noninteger limits must produce ordinary command errors, not unknown-flag errors. Diagnostics must identify the limit argument and its integer or nonnegative-value constraint. Direct helper calls must also reject negative integers and noninteger values, including strings and floats, with `LabeledError` rather than accepting or coercing them.

Valid limits affect nodesets only. Boolean, numeric, and string XPath results must retain their values and native Nushell scalar types, including when the limit is zero. Numeric XPath results remain floats rather than integers; no scalar result may be wrapped in a list or table. The cap bounds emitted rows, not XML parsing or complete XPath evaluation cost.

## API Contract

Keep the public helper’s visibility and exact four-argument interface: `execute_xpath_query(call: &EvaluatedCall, input: &Value, query: Option<Spanned<String>>, namespaces: Option<Record>) -> Result<Value, LabeledError>`. Obtain the optional limit from `EvaluatedCall`; do not introduce another helper parameter. The command and direct helper must expose the same limit and projection semantics.

Nodesets return a Nushell list of records. Retain `--output-type` values for the supported node kinds: `element`, `attribute`, `text`, `comment`, `processing_instruction`, `root`, and `namespace`. Removing name metadata must not change those type labels.

Preserve namespace lookup independently of output metadata. User-provided prefix-to-URI mappings must allow query prefixes to differ from document prefixes. Supply the standard XML namespace binding for `xml` automatically when the caller has not provided one. An explicit caller-supplied `xml` mapping takes precedence over that automatic binding; selection must use the overridden URI rather than also matching the standard XML namespace.

Preserve the helper’s focused error contract:

- A missing query returns `LabeledError` with message `problem with input data` and label `query missing`.
- An empty XPath returns `LabeledError` with message `invalid xpath query` and label `the query must not be empty`.
- A malformed XPath returns `LabeledError` with message `invalid xpath query`.
- Malformed XML returns `LabeledError` with message `Invalid XML document`.

Do not impose new fixed wording on dependency-generated parser details. Preserve the existing XPath evaluation error boundary and existing input conversion behavior without expanding the accepted input API.
