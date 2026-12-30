## Task Description
Revise the header-only C++17 reactive dataflow library in namespace `ureact`. The supplied round-one implementation retains the original library requirements except for snapshot sampling, which was deferred to this round. Restore that capability and retire the direct running-accumulation operation described below.

Applications will own running aggregation, while the library continues to provide reactive signals, event routing, latest-value holding, and sampling. These are two separate changes: snapshot is delayed original functionality to implement, whereas direct fold accumulation is existing functionality to retire.

Update the library under `repo/include/ureact/` and preserve its offline installation through `setup.sh`. All original requirements not explicitly changed below remain in force.

## Requirement Changes
Implement `snapshot(trigger, target)`. It returns a signal that samples and remembers the current settled value of `target` whenever the trigger stream fires. The sampled value comes from the target signal, not from the trigger payload. Changes to the target between triggers must not change the remembered sample.

Sampling must work with derived target signals and with immediate updates, transactions, and nested transactions. When a trigger and target updates occur within the same transaction, sample the settled target value at outermost transaction completion rather than an intermediate value. Repeated samples equal to the remembered value must obey the original value-pruning behavior, avoiding unnecessary downstream recomputations and notifications. This change does not introduce an additional default-value or alternate-entry-point contract.

Retire only the originally supported direct three-argument operation `ureact::fold(stream, initial, fn)` for per-event, value-returning accumulator callbacks of the form `fn(event, accumulator)`. Previously, this operation returned a signal initialized from the supplied accumulator and updated it for incoming events. It must now synchronously throw `std::logic_error` at the attempted fold call, before returning a signal, before any subsequent event emission, and without waiting for transaction completion. No particular exception message is required.

Keep these originally supported call expressions well-formed C++17, including their ordinary signal-result uses. Removing the public symbol, returning `void`, or causing compilation, installation, or setup failure is not an acceptable implementation of retirement.

The callback supplied to a rejected fold must not run during rejection or in response to later emissions. Rejection must not disable independent supported consumers of the source or composed streams. Do not implement retirement by dropping events, suppressing independent notifications, or corrupting transaction processing.

Curried calls, dependency-pack overloads, range callbacks, and mutable-reference callbacks are outside this retirement boundary; this task introduces no additional removal or preservation obligations for those forms. Internal machinery may remain where needed by supported adaptors. There is no private-computation or private-node-layout prohibition.

## Features to Preserve
Preserve all unretired original behavior, including:

- Mutable and derived signals, arithmetic composition, lifting, and observer lifetimes.
- Correct propagation and equal-value suppression. Diamond dependencies must remain glitch-free, and unchanged derived values must prune downstream work.
- Dynamic flattening: follow the selected inner signal, stop following the previously selected inner signal, and maintain consistent results when switching to a deeper dependency.
- Event sources and delivery, including immediate updates and batching until the outermost nested transaction completes.
- `filter`, `transform`, and their composition: deliver only admitted events and apply the requested mapping to each delivered event.
- `merge`: deliver events from its sources without inventing an ordering requirement between simultaneous emissions from different sources.
- `hold(stream, initial)`: retain the latest event value, use the last event in a transaction batch, and preserve downstream lifting and value pruning.

Independent source observers, composed-stream observers, merged-stream observers, and hold consumers must continue to work after a rejected direct fold construction. Restored snapshot sampling must coexist with routing, hold, observers, and transactions on the same graph. These requirements concern public behavior, not private attachment counts or an additional untested lifecycle contract.

## API Contract
- **Packaging:** Keep the library header-only, compatible with C++17, and available through `<ureact/ureact.hpp>` in namespace `ureact`. Preserve installation through `setup.sh`.
- **Snapshot:** `snapshot(trigger, target)` accepts a supported event stream and target signal and returns a signal of the sampled target value. Trigger events sample the settled target; target-only changes leave the remembered sample unchanged. Equal samples are pruned under the original propagation rules. Nested transactions defer sampling effects until outermost completion.
- **Retired direct fold:** `ureact::fold(stream, initial, fn)` remains a valid expression for originally supported per-event, value-returning callbacks. Its static result type must remain compatible with ordinary signal uses, including `.get()`, `observe`, and `lift`, even though execution of the call always throws `std::logic_error` and never successfully returns an accumulator signal. Throw synchronously at construction, including when the call occurs inside a transaction. Do not require an exact message.
- **Rejection effects:** The rejected fold's accumulator callback is not invoked during rejection or on later events. After catching the exception, independent supported consumers must remain usable and retain their normal delivery and batching behavior.
- **Scope:** Do not extend retirement to additional overload families or require removal of shared internal machinery. Preserve the original contracts of supported operations except for the explicitly retired direct fold behavior.
