## Task Description

Make Tengo’s `Compiled.Set` a host-data update boundary rather than a mechanism for injecting script-defined executable values. Retire assignment of compiled functions and closures, including assignment of mutable arrays and maps containing those functions, while retaining the public method and its supported host-value updates.

This change concerns executable-value injection through `Compiled.Set` in `script.go`. Go-side invocation of script-defined functions is already supported and must remain available on the existing callable objects. Do not disable script execution, callable exposure, imports, callbacks, returned functions, or cloning as a substitute for rejecting assignments.

## Requirement Changes

When an existing destination global is assigned a script-defined compiled function or closure obtained through `Compiled.Get(...).Object()` from a successfully executed script, `Compiled.Set` must return a non-nil ordinary error. Rejection applies whether the source and destination are different compiled instances or the same instance. It also applies to recursive functions and closures whose captured state has already advanced through ordinary calls.

Reject the entire update when such a function is reachable recursively through mutable `tengo.Array` elements or mutable `tengo.Map` entries. Either container may be the root, and nesting may mix arrays and maps. Do not accept part of a callable-containing graph or partially replace the destination.

Rejection must be non-destructive:

- The destination global retains its previous public type and value through `Compiled.Get`, whether it previously held a scalar, undefined, or mutable nested data. Existing destination container contents must remain intact.
- Captured mutable arrays retain their data. Related source closures retain their shared capture state and remain callable after rejection; subsequent mutations through one closure must still be visible through its related reader.
- Source callable graphs retain their container structure, entries, and callable availability. Their original mutator and reader functions must remain usable, with global mutations visible through source getters. For distinct source and destination instances, subsequent source calls must not change destination globals or the rejected destination value.

Return an error rather than panicking. Returning success after discarding the input, substituting undefined, or accepting a callable that retains its source runtime does not satisfy rejection.

The recursive rejection requirement is limited to reachability through mutable arrays and maps. It creates no additional traversal or rejection obligation for functions hidden inside custom `Object` implementations, `Error`, `ImmutableArray`, `ImmutableMap`, or `ObjectPtr`. This is not a blanket prohibition on objects whose `CanCall` method returns true.

## Features to Preserve

Preserve ordinary Go-side invocation through `CompiledFunction.Call` and `Object.Call`. Fixed-parameter and variadic calls retain their established argument semantics, recursion, results, and state changes. Implicit returns produce `UndefinedValue`; integer, floating-point, and string results retain their public object types.

Closure state persists across successive calls, including calls before and after a rejected `Set`. Closures can mutate captured outer locals, and related closures continue observing their shared captures. Ordinary global-mutating calls return their established results, and updated globals remain visible through getters and later calls. Rejected assignment must not interrupt this source-state progression.

Preserve wrong-argument-count errors with their established expected/actual count reporting. Runtime execution errors retain the `Runtime Error:` prefix, source-position information, and nested function frames. No new complete-message formatting or concrete error-class guarantee is required.

Imports remain available during ordinary callable execution, including execution through Go callbacks. Functions using imported values and functions exposed by source-module exports remain usable from Go. Source-module functions can still create callable closures. Script-defined and returned functions may still be passed into Go callbacks and invoked there.

Functions exposed inside arrays and maps remain callable without assignment through `Set`. Functions returned from Go-side calls, including closures nested in returned composite values, retain their callability, persistent state, and shared-capture semantics.

Preserve `Compiled.Clone` isolation for callable-containing instances. Source and clone remain independently usable, including nested callable graphs. Related closures share captures within each instance, while mutations through one instance do not alter the corresponding state in the other. This remains supported independently of executable injection through `Set`.

Keep supported scalar replacements and assignment of function-free mutable arrays and maps, including mixed nesting. Supported host-callable objects such as `tengo.UserFunction` remain assignable both directly and inside mutable containers, and remain callable through public readback. Unknown global names continue returning errors. Preserve the existing host-value conversion boundary without introducing additional conversions or storage-identity guarantees.

Existing parser, compiler, script, source-module, and compiled-instance APIs remain outside this scoped retirement, with their established behavior unchanged rather than expanded into new compatibility promises.

## API Contract

Keep `func (c *Compiled) Set(name string, value interface{}) error`. For the direct script-defined executable values and mutable callable graphs described above, assignment to an existing global returns a non-nil error and leaves destination state unchanged. Supported host-value updates return nil on success; unknown names return an error. No particular new rejection message, concrete error type, or exported exception is required.

Keep `func (o *CompiledFunction) Call(args ...Object) (Object, error)` and the existing `Object.Call` interface. Their established results, errors, captures, imports, and global-state behavior remain supported for callable values exposed through globals, nested or returned composites, source-module exports, and callback arguments without executable injection through `Set`.

Keep `func (c *Compiled) Clone() *Compiled`, retaining capture sharing within each instance and callable-state isolation from its source. These contracts are defined by public observations; private runtime fields, helper names, aliases, and storage layout are not part of the required API.
