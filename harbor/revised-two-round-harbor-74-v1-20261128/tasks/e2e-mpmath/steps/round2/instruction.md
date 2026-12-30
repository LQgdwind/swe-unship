## Task Description

Complete mpmath's symbolic number-identification functionality and retire numerical integration through the top-level exports `mpmath.quad`, `mpmath.quadgl`, and `mpmath.quadosc`.

Number identification should attempt to recognize closed forms for real numbers and return human-readable symbolic expressions. Numerical integration is being removed from the named public service boundary: users needing quadrature should use a dedicated integration package. Keep all three integration names importable and callable as compatibility tombstones, but have the retired operations raise the built-in `NotImplementedError` rather than return integration results.

Preserve the arbitrary-precision numerical core and existing non-integration services. The integration change is limited to these three top-level entry points; it does not prescribe removing context methods or internal numerical machinery.

## Requirement Changes

Implement `identify(x)`, which attempts closed-form recognition for a real number and returns a symbolic string when recognition succeeds. Support rational, algebraic, exponential, logarithmic, and named-constant expressions, including recognition using explicitly supplied constant names. Results must be readable mathematical expressions using arithmetic operators, function calls, and constant names as appropriate—not merely decimal renderings of the input. They must agree numerically with the input at the active working precision. Equivalent expressions are acceptable unless a particular spelling is part of the original contract; in particular, `identify(e)` returns `'exp(1)'`.

Replace successful numerical integration through the three named exports with explicit rejection. Calls using the formerly supported callable-and-interval forms must reach a callable public entry point and raise `NotImplementedError`. Removing the exports, breaking package import, returning a sentinel, or returning an inaccurate integral does not satisfy this requirement.

The retired integration capabilities include:

- Adaptive integration of smooth functions over finite intervals.
- Adaptive integration with integrable endpoint singularities.
- Improper integration over infinite intervals.
- Gauss–Legendre integration through `quadgl`.
- Oscillatory integration through `quadosc` with an explicit `period`.
- Multidimensional rectangular integration through `quad`, with one interval per variable.

Do not broaden this removal to other numerical services or add stricter retirement semantics beyond the stated rejection contract.

## Features to Preserve

All other original library requirements remain in force. In particular, preserve the following adjacent numerical capabilities and their original working-precision behavior:

- Contextual precision through `mp.dps`, including elementary functions and constants.
- Numerical differentiation, Taylor coefficients, and Padé approximation.
- Accelerated summation and infinite products, including default summation behavior and explicitly selected Richardson extrapolation.
- Scalar root finding, including the default solver and explicitly selected secant solver.
- Extrapolated limits, callable ODE solutions, and inverse Laplace transforms using the Talbot method.
- PSLQ integer-relation detection, including algebraic and logarithmic relations. Restoring identification must not replace or disable PSLQ.

Retiring the top-level integration exports must not make these retained services fail simply because they share lower-level machinery with quadrature. Internal implementation structure remains your choice, provided the public behavior is preserved.

## API Contract

`mpmath.identify(x)` remains directly importable from the top-level package and must perform closed-form recognition rather than remain a deferred placeholder. Successful recognition returns a string expression. Recognition using supplied named constants must also be supported through `identify(x, constants=[...])`. Expressions must represent the recognized mathematical value rather than encode the input as an arbitrary decimal literal.

The following top-level integration interfaces remain importable and callable, but reject their formerly supported operations with built-in `NotImplementedError`:

- `mpmath.quad(f, interval)` for finite, endpoint-singular, and improper integration.
- `mpmath.quad(f, x_interval, y_interval)` for multidimensional rectangular integration.
- `mpmath.quadgl(f, interval)` for Gauss–Legendre integration.
- `mpmath.quadosc(f, interval, period=...)` for period-assisted oscillatory integration.

These calls must not return numerical integration results. No exact exception message, malformed-input behavior, or integrand-evaluation ordering is specified. No additional guarantees are introduced for `quadosc` options such as `omega`, `zeros`, or an omitted `period`.

This retirement contract applies only to the named top-level exports. It does not require deleting context-level integration methods, private helpers, or internal modules, nor does it establish a new public preservation requirement for those internals. All unchanged public APIs retain their original contracts.
