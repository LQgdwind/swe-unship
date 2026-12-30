## Task Description

Retire implicit circular-domain execution from Numba's stencil API while keeping existing stencil declarations loadable. Applications that need periodic topology should express that transformation explicitly rather than selecting the `wrap` boundary mode. Existing modules must still be able to declare their kernels and import them while execution sites are migrated incrementally.

This is a selective capability retirement, not a rollback of boundary-mode support. Keep `numba.stencil` available, retain the other boundary modes, and preserve existing stencil functionality outside circular execution within its currently supported boundaries.

## Requirement Changes

Remove execution of stencils whose scalar boundary mode is `wrap`. This applies to direct Python invocation and calls from both serial `njit` and `njit(parallel=True)` functions. It applies equally when the declaration supplies `neighborhood` or `standard_indexing`, or the invocation supplies caller-owned output through `out`.

Remove execution of any per-dimension mode tuple containing `wrap`. Reject the entire stencil execution, even when the other dimensions select retained modes. Do not evaluate only the retained dimensions, and do not silently replace circular behavior with `constant`, `nearest`, `reflect`, or `symmetric` behavior.

Otherwise valid scalar-`wrap` and wrap-containing tuple declarations must still construct callable stencil objects. Both positional scalar mode selection and keyword `mode` selection remain accepted declaration forms. Do not move retirement rejection to decoration time. Constructing a lazily compiled caller that refers to such a stencil must likewise remain possible; rejection belongs to compilation or invocation of the execution attempt.

The change does not retire per-dimension selection itself. Tuples composed exclusively of retained modes must remain supported within the existing execution boundary, including mixed `symmetric`/`reflect` evaluation.

## Features to Preserve

Preserve the following retirement-adjacent numerical and validation behavior:

- `constant` remains the default mode, with default `cval` equal to `0`. For newly allocated results, excluded boundary positions contain the applicable `cval`; the kernel is not applied at those positions. Valid interior positions retain their existing kernel results.
- Explicit constant mode continues to honor a supplied `cval`, including when writing into caller-supplied output. In that case, excluded boundary positions receive the explicit constant and computed interior positions receive the kernel result, replacing previous output contents as appropriate.
- `nearest` continues to clamp out-of-range accesses to the nearest edge. Preserve its existing one-dimensional, multidimensional, and parallel behavior, including offsets far beyond the array extent.
- `reflect` continues to mirror without repeating the edge. Preserve its existing one-dimensional, multidimensional, and parallel numerical behavior, including small and singleton arrays and accesses that require `cval` fallback.
- `symmetric` continues to mirror while repeating the edge, retaining its observable distinction from `reflect`. Preserve its existing direct and parallel behavior and its per-access `cval` fallback.
- Reflection remains a single reflection, not repeated normalization until an index becomes valid. For `reflect` and `symmetric`, an access whose reflected index is still out of bounds contributes `cval` for that access. Other valid contributions in the same kernel evaluation remain unaffected.
- A mode tuple must match the input array's dimensionality. Preserve invocation-time rejection of mismatched tuples composed of retained modes, as well as mismatched wrap-containing tuples whose declarations are constructed beforehand.
- Invalid mode selection continues to raise `NumbaValueError`.

Keep existing supported stencil interfaces for `cval`, `neighborhood`, `standard_indexing`, multiple inputs, caller-supplied output, and compiled calls when they do not require retired circular execution. Preserve their existing semantics rather than expanding their accepted input classes or introducing new option combinations.

## API Contract

The public entry point remains `numba.stencil(func_or_mode='constant', **options)`. Existing direct decoration and mode-selecting decorator forms remain available. Applying a valid declaration to a kernel produces the existing callable stencil abstraction; no particular private class identity or internal representation is required.

Invocation continues through the returned callable's existing `kernel(*args, **kwargs)` interface, including supported `out` usage and integration with `njit` callers. Successful retained-mode calls keep their existing array-result and output-writing semantics.

Retired execution must fail through existing Numba exception types:

- Direct invocation of a scalar-`wrap` or wrap-containing tuple stencil raises `numba.core.errors.NumbaValueError`.
- Compiling or invoking a serial or parallel compiled caller that attempts retired-mode execution raises an existing `numba.core.errors.NumbaError`-family exception. Compiler wrapping is acceptable; rejection must be observable by the first compiled invocation.
- A dimensionally mismatched mode tuple raises `NumbaValueError` on direct invocation. When a tuple also contains `wrap`, no precedence between dimensionality validation and retirement rejection is required.

No exact diagnostic wording is prescribed for these rejection boundaries. Invalid-mode rejection has no stronger timing guarantee than the existing declaration-or-execution boundary.

No post-rejection contents of `out`, output return-object identity, allocation strategy, or new storage-layout guarantee is introduced. In particular, this task does not prescribe preservation of nonzero prefilled boundary values when `cval` is omitted. Private helper exports, internal import aliases, and the existence or membership of internal mode tables are not part of this contract.
