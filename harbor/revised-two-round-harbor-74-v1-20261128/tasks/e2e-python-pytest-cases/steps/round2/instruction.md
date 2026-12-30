## Task Description

Complete the second round of `pytest_cases`, a plugin for separating test code from case functions and providing extended parametrization and fixture utilities.

Round one provides the case collection, parametrization, fixture, and utility toolkit without active-case introspection. Round two must implement that deferred original capability and independently apply a focused change to the public exception helpers.

Restrict `pytest_cases.assert_exception` and `pytest_cases.unfold_expected_err` to exception-type specifications. Retire their regex-string, exception-instance, and validation-callable specification modes while keeping both functions publicly importable. The goal is a predictable, type-oriented interface: users who need representation matching, equality checks, or custom validation should write those assertions explicitly in their tests.

Keep the rest of the plugin working. This is not a redesign of case collection, fixture handling, or exception-type context-manager behavior. Update the documentation of both exception helpers to describe their type-only interface and rejection behavior.

## Requirement Changes

**Implement the deferred active-case introspection capability.**

Provide `get_current_cases(request_or_item)` and the equivalent `current_cases` fixture. They must identify the cases active for the current test item, including their actual case IDs, original case-function identities, and parameter values.

Support ordinary cases, parametrized cases, fixture-backed cases, cases supplying multiple arguments, and multiple case sources. When a case parameter is supplied through a lazy value or fixture reference, introspection must report the resolved value passed to the case, including tuple projections, rather than an internal wrapper or selection marker. Preserve ordinary parameter values unchanged.

Introspection must not cause an otherwise unused fixture to execute.

**Retire the three non-type exception-specification modes.**

Both exception helpers must reject regex strings, exception instances, and ordinary validation callables with `ValueError`.

For `assert_exception`, rejection must occur during the function call itself, even if the caller never enters the returned context manager. Do not defer rejection until context-manager entry or until a wrapped block raises an exception.

For `unfold_expected_err`, reject these specifications directly instead of returning normalization results for them. Its public behavior is required independently of whether the helpers share internal machinery.

Rejection must not execute a supplied validator or invoke a supplied exception instance's custom equality. The retired modes must no longer remain available as successful public matching or normalization paths.

No exact rejection message is required. This change does not specify behavior for other unsupported inputs, add new keyword forms, or require a particular private implementation structure.

## Features to Preserve

Keep the package importable as `pytest_cases` and usable as an installed plugin. After installation, its plugin features and public fixtures must be available without manual plugin loading or user configuration changes.

Preserve the surrounding public toolkit:

- Case collection and `parametrize_with_cases`: source-definition ordering, case IDs, explicit sources, automatic companion-module discovery, filtering, fixture-dependent and parametrized cases, multiple argument names, callable IDs, and use on fixtures.
- Programmatic case collection and argument conversion through `get_all_cases` and `get_parametrize_args`.
- Enhanced `parametrize`: plain values, tuple unpacking, custom IDs, per-value marks, execution-time lazy values, and fixture references, including references to parametrized fixtures.
- Fixture APIs: parameter expansion, custom names, tuple unpacking, union members and nested unions, existing union ID styles, parameter-driven fixture creation, and generator-fixture teardown.
- Case metadata helpers: ID derivation and overrides, tags and marks, metadata copying, tag queries, class-wide tags, and case class/function recognition with existing naming-check controls.

Preserve exception-type checking in `assert_exception`. It remains a context manager that accepts and suppresses a matching exception, including a subclass instance. A nonmatching raised exception or a block that raises nothing must fail with `AssertionError` or a subclass.

Preserve exception-type normalization in `unfold_expected_err`, including the four-element tuple shape and the identity of the supplied exception class.

These preservation requirements do not reinstate the retired exception-specification modes at either public helper.

## API Contract

**`pytest_cases.get_current_cases(request_or_item)`**

Accept a framework request or the corresponding active test item. Return a dictionary describing its active cases.

For arguments parametrized with cases, map each argument name to a `Case` namedtuple with fields `(id, func, params)`:

- `id` is the actual case ID used by case parametrization.
- `func` is the original case function, preserving its identity rather than substituting a generated fixture or wrapper.
- `params` is a dictionary of the case function's own parameter values, or `{}` for an unparametrized case.

If one case supplies multiple test arguments, include an entry for each argument. Keep distinct case sources associated with their respective arguments. For active fixtures parametrized with cases, retain the fixture-name mapping to a nested dictionary of case-fed argument names and their case records. Nested case parameters retain their case-record representation.

For ordinary case parameters, report the values actually passed to the case. Resolve lazy values and fixture references, including projected tuple elements, while leaving ordinary parameter values unchanged.

**`current_cases` fixture**

Expose the same mapping as `get_current_cases(request)`. Calling `get_current_cases` with the corresponding active item must give equivalent contents.

**`pytest_cases.assert_exception(expected)`**

Keep the existing single-argument public calling form. An exception-type specification returns a context manager:

- If the body raises an instance of the expected type, including a subclass instance, the assertion succeeds and suppresses that exception.
- If the body raises a different type, raise `AssertionError` or a subclass of it.
- If the body raises nothing, raise `AssertionError`.

A regex string, exception instance, or validation callable raises `ValueError` immediately when `assert_exception` is called. Do not invoke a supplied validator or perform equality comparison on a supplied exception instance while rejecting it. No exact error message is required.

**`pytest_cases.unfold_expected_err(expected_e)`**

Keep the existing single-argument public calling form. Given an exception class `T`, return `(T, None, None, None)`, preserving the identity of `T`.

Given a regex string, exception instance, or validation callable, raise `ValueError` during the call rather than returning a pattern, instance, or validator normalization result. Rejection must not invoke the supplied validator or perform equality comparison on the supplied exception instance. No exact error message is required.

Both exception helpers must remain importable from `pytest_cases`. Private classes, helper layout, and internal import aliases are not additional public API requirements.
