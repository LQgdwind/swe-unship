## Task Description

Retire Kea’s Atomic Signal Selector Engine and consolidate observable selector execution and React subscriptions on the existing Redux/reselect behavior. This is a feature retirement, not a repair or replacement of fine-grained signal optimizations. Remove the separate signal dependency-tracking, diagnostic, execution, and subscription capability while preserving ordinary selector correctness, memoization, lifecycle events, and connected mounting behavior.

Existing applications that pass `atomicSelectors: true` must still be able to build and mount logic, dispatch actions, read values and selectors, and use React hooks. Keep the option as an accepted compatibility setting, but it must no longer enable different selector execution or subscription semantics.

## Requirement Changes

Selectors must use ordinary input-based memoization rather than avoiding invalidation based on individual properties or collection accesses. For a primed derived selector consuming a reducer value, the following immutable replacements must cause exactly one additional computation on the next read:

- Replacing a consumed object while changing an unread sibling property, even though the selected property remains unchanged. This applies with `atomicSelectors` true, false, or omitted.
- Replacing a consumed `Map` while changing an unselected key. The selected lookup must remain correct, and a subsequent replacement changing the selected key must return the updated value with exactly one additional computation.
- Replacing a consumed `Set` by adding an unrelated member. Selected membership must remain correct; subsequently removing the selected member must return `false` with exactly one additional computation.
- Replacing a consumed array by changing an element beyond an earlier successful `includes()` match. Membership must remain correct; subsequently replacing the matching element so the value is absent must return `false` with exactly one additional computation.

Retire signal-specific React render suppression. When a selector consumes a reducer object and returns a fresh object containing a selected property, replacing the reducer object to change an unread sibling must recompute the derived result, produce a different result reference, and increase renders of its `useValues` subscriber. The displayed selected property must remain correct immediately after that update. A subsequent change to the displayed property must reach the DOM and increase renders. No exact additional React render count is required.

Remove `selectorHealth` as a callable diagnostic API. Its value must be `undefined` on built logic before mounting, immediately after mounting, and after successful selector evaluation, as well as on the logic wrapper. This applies when `atomicSelectors` is true, false, or omitted. An empty-report function or a function that throws does not satisfy removal.

Retire atomic selector-graph cycle rejection during building or mounting. Mutually dependent local selector definitions must be able to build, mount, and release without evaluating their cyclic values. Do not remove unrelated circular-build safeguards. Behavior when cyclic selector values are actually evaluated is unspecified.

## Features to Preserve

Preserve initial and relevant-update correctness for object-property selection, deeply nested property access, `Map` lookups, `Set` membership, and array membership. A relevant immutable update to a primed nested-property selector must produce the updated value with exactly one additional computation.

Ordinary unchanged-input memoization must remain effective, including when the compatibility option is enabled: repeated reads with unchanged inputs must not invoke the compute function again. Preserve the established Redux/reselect custom-memoization API and its existing semantics, including `resultEqualityCheck` reuse of the prior selected-result reference when the configured comparison considers a new result equal. Preserve that established behavior with `atomicSelectors` omitted; this retirement does not introduce a separate historical custom-memoization guarantee for the removed signal engine.

Preserve selector composition and multi-level propagation. Direct reads of a composed selector must return correct results both before and after a relevant action, including a selector whose input is another derived selector. When an upstream selector recomputes but returns the same primitive input to a downstream selector, the downstream compute function must remain memoized. A dependent selector that also consumes a changed reducer object must still recompute correctly. Relevant updates must propagate through the chain with one additional computation at each affected level.

When one action changes multiple properties consumed by a primed selector, the next read must return the updated combined result with exactly one additional computation, not one computation per changed property.

Preserve normal mounting and release lifecycle behavior, including with `atomicSelectors: true`. Plugin hooks must run before the corresponding logic hooks for `beforeMount`, `afterMount`, `beforeUnmount`, and `afterUnmount`, in their established lifecycle order. Connected children must mount before their parent; the parent must unmount before its connected children. The same wrapper must return correct selector values across mounting, reading, unmounting, remounting, and reading again. No diagnostic metadata identity or selector-function identity across remounts is required.

## API Contract

- `resetContext(options: ContextOptions = {}, initial = false): Context` retains its existing signature and return type. JavaScript and TypeScript consumers must continue to accept `atomicSelectors: true`, `atomicSelectors: false`, and omission of the option without casts. The default remains false. Passing true is valid and must be a no-op for selector execution and subscriptions; no particular internal storage representation is required.
- Public `kea` wrappers, `wrapper.build()`, `logic.actions`, `logic.selectors`, `logic.values`, mount/release operations, and existing React hook forms retain their established semantic boundaries. This retirement does not broaden adjacent APIs.
- Selectors retain their state/props interface. Calls without explicit state or props continue to use the current store state and built logic’s props. Explicit state/props calls must honor the supplied arguments on successive reads. Built-props selector reads and value reads must remain correct across actions.
- `mount()` continues to return a release function. For unevaluated mutually dependent local selectors, mounting must succeed and report mounted state; successful release must report unmounted state. Recursive wrapper building remains rejected, including with the compatibility option enabled, with the existing circular-build error behavior.
- Diagnostic removal is an observable API requirement, not a requirement to retain private atomic modules, aliases, metadata containers, or storage identities. Physical deletion of dormant private implementation files is not itself part of this contract.
