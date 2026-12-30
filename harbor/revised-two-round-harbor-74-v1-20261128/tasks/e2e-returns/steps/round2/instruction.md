## Task Description

Update the existing `returns` library in two independent areas: restore the deep trampoline stack-safety requirement deferred from round one, and make automatic currying accept positional invocations only.

Round one already provides the basic trampoline API, captured arguments, iteration over raw deferred calls, and correct ordinary shallow recursion results. Extend that implementation to support deep recursion through the decorated function’s own name. Separately, retire keyword application through `curry` while preserving positional currying and the keyword-capable `partial` API.

Keep the existing public imports available. All other original library requirements remain unchanged.

## Requirement Changes

Restore the original stack-safety guarantee in `returns.trampolines`. `Trampoline(func, *args, **kwargs)` represents a deferred call: construction must not execute the function, and calling the object executes it with the captured arguments. The `trampoline` decorator invokes its function and repeatedly executes returned `Trampoline` objects until it obtains a non-`Trampoline` value, which it returns.

This must remain stack-safe when a decorated function returns a `Trampoline` targeting its own decorated name. Such computations must complete at depths far beyond the interpreter’s recursion limit without growing the Python call stack with recursion depth or raising `RecursionError`. Preserve the result, positional argument order, keyword accumulator values, and observable body-call sequence: deferred steps must not be skipped or repeated.

Retire keyword invocation through `returns.curry.curry`:

- Calling the initial curried callable or any intermediate curried callable with a nonempty keyword argument dictionary must immediately raise `TypeError`, without executing the wrapped function body.
- Apply this rule to keyword-only invocations, mixed positional-and-keyword invocations, keywords naming declared parameters, and keywords that the wrapped function could otherwise collect through `**kwargs`.
- Do not accumulate, merge, or use keyword values supplied through a rejected call to satisfy parameters in a later invocation.
- A rejected call must not consume or modify previously accumulated positional arguments. Existing intermediate callables must remain reusable.
- Decoration itself remains supported for functions declaring positional-or-keyword parameters, keyword-only parameters, `*args`, or `**kwargs`. This is an invocation restriction, not a restriction on function declarations. If a required keyword-only parameter cannot be satisfied by positional calls, keep returning an intermediate callable rather than executing the body or rejecting decoration.

Do not retire keyword support from `returns.curry.partial`. It remains the explicit API for positional and named-argument pre-binding.

## Features to Preserve

Preserve positional currying for functions with ordinary positional-or-keyword declarations. For example, a three-argument function must still support all-positional application in one call or in successive groups of one or more arguments. Supplying too few required arguments returns a callable awaiting the rest; completing the arguments executes the wrapped function and returns its result.

Preserve reusable, immutable positional intermediates. Completing an intermediate callable must not alter the arguments it remembers, and later completions may supply different remaining values. This also applies after a rejected keyword invocation.

Preserve the wrapped function’s docstring and the existing positional argument-error behavior. Excess positional arguments must raise `TypeError` without executing the body. Unknown keywords must still raise `TypeError`; the new rule rejects all nonempty keyword invocations, including previously valid ones.

Preserve eager invocation for functions whose parameters are purely variadic positional arguments. A function declared with only `*args` has no fixed arity to accumulate: its first call, including a zero-argument call, executes it immediately. Any subsequent call acts on the returned value, not on another curry stage.

Preserve `partial` as a typed wrapper around `functools.partial`, supporting both positional and named pre-binding and compatible arguments supplied when the resulting callable is invoked.

Preserve the basic trampoline behavior already available in round one: lazy construction, captured positional and keyword arguments, terminal results, ordered execution of chains of raw deferred calls, and correct shallow decorated recursion. Keyword arguments in trampoline calls remain supported; the curry keyword restriction does not apply to them.

## API Contract

Keep these public APIs available:

- `from returns.curry import curry, partial`
- `from returns.trampolines import Trampoline, trampoline`

`curry(function)` returns a callable supporting positional application and intermediate positional accumulation. Every initial or intermediate curry wrapper rejects a nonempty keyword argument dictionary with `TypeError` before the wrapped body executes. Rejection leaves existing positional state reusable. No particular exception message is required.

`partial(function, *args, **kwargs)` retains its existing behavior, including named-argument support.

`Trampoline(func, *args, **kwargs)` captures a deferred call without executing it. Calling the object executes the captured call. `trampoline(function)` returns a callable that resolves deferred calls to a terminal result, including deep self-recursion through the decorated name without recursive stack growth.

Do not introduce additional signature-reflection, annotation, wrapper-identity, exception-message, or private-helper-call requirements. The curry change concerns observable rejection, non-use of rejected keyword values, absence of wrapped-body execution, and preservation of positional state; it does not prescribe internal binding structures.
