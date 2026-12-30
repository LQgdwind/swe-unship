## Task Description
Update the existing Jamal Java macro-processing library in two distinct ways: complete the conditional predicates deferred from the first implementation phase, and retire multi-variable tuple binding in parenthesized-list `for` loops.

Work from the supplied first-phase implementation, not from an empty project. That implementation retains the original macro language, including tuple loops, but omits `if [isDefined]`, `[lessThan=N]`, and `[greaterThan=N]`. Implement those deferred predicates now while removing the specified tuple-loop capability. Keep the remaining original functionality and public API intact.

## Requirement Changes
Restore these original `if` modifiers:

- `[isDefined]`: the condition is true if and only if it names a currently defined macro visible in the current scope. Respect inherited definitions and scope shadowing. An undefined marker is not an active definition; redefining the name makes it visible again.
- `[lessThan=N]`: compare the condition, parsed as an integer, strictly with N; select the true branch when the condition is less than N.
- `[greaterThan=N]`: compare the condition, parsed as an integer, strictly with N; select the true branch when the condition is greater than N.

Equality satisfies neither strict comparison. Preserve composition with `[not]` and `[eval]`: negation reverses the predicate result, and evaluation expands the condition before applying the predicate. Both true and false outcomes must select the appropriate branch. These are additions to the first-phase implementation, not replacements for its existing conditional behavior.

Separately, retire parenthesized-list `for ... in (...)` invocations that declare two or more loop variables. These invocations previously bound each list item's positional fields to multiple variables. They must now raise `javax0.jamal.api.BadSyntax` through the public `Processor.process(String)` entry point instead of rendering iterations.

The retirement also applies when the tuple declaration uses:

- `join` to separate rendered iterations;
- `trim` to trim tuple fields;
- `skipEmpty`, including its combination with `join`;
- `lenient` to tolerate differing field counts;
- `evalist` to evaluate the parenthesized list expression.

None of these modifiers restores tuple binding. Do not silently accept a retired declaration by returning empty output, discarding extra variables, or treating the declaration as a single variable. An unrelated exception is not a substitute for `BadSyntax`.

The retirement is limited to this parenthesized-list tuple-loop capability. It does not introduce a new removal boundary for other syntaxes, parser APIs, direct built-in calls, or internal helpers. No exact diagnostic text or rejection timing is required, and the `evalist` retirement adds no evaluation-order or side-effect guarantee.

## Features to Preserve
All original requirements remain active except for the tuple-loop behavior explicitly retired above. In particular:

- Preserve bare single-variable iteration over parenthesized lists. Iteration results concatenate without a separator by default.
- Preserve single-variable `trim`, `skipEmpty`, and `join`, including their documented composition. Do not remove these options globally to reject tuple declarations.
- Preserve single-variable `evalist`: evaluate or expand the parenthesized list expression before splitting it into items.
- Preserve `#` pre-expansion over the whole built-in invocation body, including its use with single-variable loops and macros in their templates.
- Preserve user-defined macro parameters, including comma-separated parameter declarations, verbatim results, and tail arguments. Removing tuple-loop declarations must not remove multi-parameter `define` declarations.
- Preserve named-scope shadowing and restoration, inheritance of outer definitions, and the original export and definition-lifetime rules.
- Preserve ordinary conditional truthiness, optional else branches, `[not]`, and `[eval]`. The restored predicates must integrate with these existing behaviors.
- Preserve the rest of the original macro language, including invocation and recursive-evaluation rules, delimiter handling, undefined-reference handling, and all other originally required built-ins.

Keep Java 11+ compatibility, the existing package structure, SPI discovery of built-in macros, and the dependency-free library design. Retain the existing build integration.

## API Contract
The concrete public entry point remains `new javax0.jamal.engine.Processor(open, close)`. It implements `javax0.jamal.api.Processor` and supports closing through the existing API. With the usual delimiters, callers construct `new javax0.jamal.engine.Processor("{", "}")` and call `process(String)` to obtain the expanded text.

Preserve the existing public interfaces and methods, including `process(String)`, `process(Input)`, `getRegister()`, `define(Identified)`, `defineGlobal(Identified)`, `separators(open, close)`, and `close()`. Preserve the original `Macro`, `Input`, `MacroRegister`, and user-defined macro contracts.

The restored conditional predicates return the branch selected by visible macro existence or strict integer comparison, with the existing negation and condition-evaluation modifiers applied. Retired parenthesized-list tuple declarations must fail at `Processor.process(String)` with the existing checked exception `javax0.jamal.api.BadSyntax`. This public behavior is the required boundary; no particular private implementation or helper-call structure is prescribed.
