## Task Description

Retire the language-provided expression-form recovery builtin `try(expression, fallback)` and make explicit `try { ... } catch { ... }` blocks the supported language recovery mechanism. This is a focused retirement: preserve structured error handling and the rest of the expression language. The change must be enforced while resolving builtins during compilation, without requiring a particular registry representation, bytecode layout, diagnostic string, or concrete internal error type.

## Requirement Changes

Calls that resolve to the language-provided `try` builtin must cause `expr.Compile` to return a non-nil error. Reject every arity because no language-builtin expression-form `try` call remains supported. The rejection applies to standalone calls, calls embedded in arithmetic, comparisons, conditionals, coalescing, pipelines, nested expressions, and calls whose execution would never be reached. It also applies when the call appears inside a structured try body or catch handler; an enclosing recovery block cannot catch a compile-time rejection. Conversely, block syntax used as an argument does not make the retired outer builtin valid.

Do not emulate the retired behavior by evaluating arguments eagerly, returning an argument directly, or generating an executable fallback program. Compilation must fail before execution, regardless of whether the first expression would succeed, return nil, or throw at runtime. Calls with missing, single, or excess arguments remain rejected when no user override is present; there is no supported builtin arity.

Preserve name-resolution boundaries. An ordinary callable supplied through `expr.Env(env)` under the name `try` remains a normal user function and must compile and run according to its own argument and return contract. Explicit builtin selection with `::try(...)` remains rejected even when that environment override exists. The retirement must not alter unrelated environment access, function overrides, pipe handling, or expression evaluation.

The existing retry association correction is part of the final behavior: after an inner block succeeds or completes its handler, `retry` in an enclosing catch must re-execute the enclosing try body rather than the completed inner body. This must hold with optimization enabled and disabled, while preserving independent retry state for nested catches.

## Features to Preserve

Preserve structured recovery in all existing supported contexts. `try { expression } catch { handler }` catches runtime failures such as invalid indexing and conversion failures, returns the handler result, and leaves a successful try result unchanged without evaluating the handler. Block expressions remain composable inside arithmetic, comparisons, conditionals, and nil coalescing, including string, map, and nil results. Nested blocks remain supported, and failures from inner handlers can propagate to enclosing handlers.

Named catches continue to bind the caught error for language-level use. Converting a deliberately thrown value with `string` preserves its message, including non-string throw values, and nested handlers can rethrow that message. Do not require a particular Go representation for the binding or add unsupported binding-scope guarantees.

Filtered catches using `catch name is "substring"` continue to match when the error message contains the substring. A nonmatching filter must not execute its handler and must allow an enclosing matching or unfiltered block to recover. Nested matching filters retain inner-handler precedence and remain compatible with error binding, nil results, cleanup, throwing, and retry.

An optional `finally { cleanup }` continues to execute after successful completion and handled failure. Its ordinary result does not replace the try or catch result, cleanup executes once for an ordinary completed block, and nested blocks retain their respective cleanup execution. If the finally body throws, that error overrides the earlier result and can be recovered by an enclosing block.

`throw(value)` remains a one-argument builtin whose error message is the value's string conversion; missing or excess arguments remain compilation errors. `retry` remains valid only inside a catch, re-executes the associated try body and environment callbacks, and permits three retries after the initial attempt. Success on the final permitted retry is valid; a further retry raises the distinct exhaustion error without another attempt. Retry outside a catch remains a runtime error recoverable by an enclosing block. Preserve named catches, filters, cleanup combinations, nested retry behavior, callback re-execution, and the associated outer-retry boundary described above.

`errtype(err)` remains a one-argument classifier. It returns `"index"` for bounds failures, `"conversion"` for conversion failures, `"type"` for type-mismatch or assertion failures, `"nil"` for nil-pointer or reference failures, `"retry"` for retry exhaustion, `"custom"` for other errors including ordinary `throw` errors, and `"none"` for nil input. Missing or excess arguments remain compilation errors.

## API Contract

Keep the public Go API unchanged:

- `expr.Compile(input string, ops ...expr.Option) (*vm.Program, error)` returns a program for supported expressions and reports every retired builtin-resolving `try` call through its existing error return before execution.
- `expr.Run(program *vm.Program, env any) (any, error)` continues to return the evaluated value and runtime error under the existing execution contract.
- `expr.Env(env any)` continues to provide compilation environment information, including ordinary callable overrides named `try`.

No exact retirement diagnostic text, new public error type, builtin registry deletion, annotation, serialization format, storage identity, or bytecode arrangement is required. Retained error handling must preserve its existing values, side effects, propagation rules, retry boundaries, cleanup behavior, and classifier strings. The task introduces no broader input-type, environment-type, or unrelated language-feature expansion.
