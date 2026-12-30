## Task Description

Update context-aware fallback operations in `core/breaker` to permit explicitly supplied local or cached recovery after cancellation or deadline expiration. Support recovery both when the context is already completed at entry and when an admitted request returns an error matching its context’s subsequent completion error.

Apply the change to `Breaker.DoWithFallbackCtx` and `Breaker.DoWithFallbackAcceptableCtx`, their package-level named-breaker convenience functions, and the corresponding methods returned by `NopBreaker()`. Use existing public interfaces and callback types. Keep the change confined to these recovery boundaries rather than changing breaker admission algorithms or introducing general application-error recovery.

## Requirement Changes

Replace completed-context fallback suppression on the affected operations. For a non-nil context already completed at entry and a non-nil fallback, invoke fallback exactly once with the exact `ctx.Err()` value and return its result unchanged, including nil. This applies to both cancellation and deadline expiration. Do not substitute a cancellation cause or service-unavailable error for the context error.

This branch must skip request execution and acceptable-predicate evaluation, bypass breaker admission, and record no success, failure, drop, or other breaker event. The same behavior applies through ordinary instances, named convenience functions, and no-operation breakers.

Preserve the following boundaries:

- A nil fallback remains absent. With a completed context, return `ctx.Err()` without executing request or acceptable. Do not invoke an absent callback or manufacture a replacement callback.
- `AllowCtx`, `DoCtx`, and `DoWithAcceptableCtx` retain completed-context preflight across ordinary breakers, package-level functions, and `NopBreaker()`. For cancellation or deadline expiration, return `ctx.Err()`, skip request and acceptable callbacks, and return a nil `Promise` from `AllowCtx`. These operations gain no recovery path.
- Outside the matching in-flight recovery below, admitted requests retain their actual results. Successful requests and unrelated application errors do not invoke fallback, even when the request completes its context. Ordinary acceptable-aware calls classify the actual request result without replacing the returned error merely because it is acceptable.
- Plain or wrapped cancellation and deadline errors do not trigger recovery while the operation’s context remains active. A completed context is also insufficient unless the request error matches that context’s actual completion error under `errors.Is`. Cancellation and deadline expiration are not interchangeable, including when wrapped.

Keep non-context operations unchanged. Preserve adaptive admission, weighting, force-pass timing, self-protection, rolling-window mechanics, distinct success/failure/drop accounting, panic handling and re-propagation, error-reason history, logging, and promise behavior. Existing SQL, mapping, adaptive-shedding, collection, Bloom-filter, and other unrelated functionality remains outside this change and must retain its existing behavior.

## New Requirements

Add in-flight cancellation recovery through the same fallback-bearing context APIs. Recovery is eligible only when the context was active at entry, the request was admitted and executed, the request returned a non-nil error, `ctx.Err()` is now non-nil, `errors.Is(requestError, ctx.Err())` is true, and fallback is non-nil. Support cancellation and deadline expiration with plain and wrapped request errors.

When eligible, invoke fallback exactly once with the request’s actual error, preserving its identity and wrapping. Return the fallback result unchanged, whether nil or an error. Do not replace the callback argument with the unwrapped context error. With nil fallback, return the actual request error unchanged instead. A request returning nil or an unrelated error must not activate recovery merely because its context completed during execution.

For ordinary breakers, complete the request’s existing classification and event accounting before invoking recovery. Acceptable-aware calls evaluate the supplied predicate exactly once with the actual request result before fallback. Recovery eligibility is independent of whether the predicate accepts the matching error: an accepted error retains its ordinary success accounting, while a rejected error retains its ordinary failure accounting. The basic family retains default classification that accepts only nil request errors.

The fallback result must not retroactively replace the recorded request outcome. Successful recovery must neither erase a recorded failure nor append a success event. Recovery adds no success, failure, drop, or separate recovery event. `NopBreaker()` continues without breaker accounting and never evaluates acceptable predicates, including during recovery.

## API Contract

Retain `Breaker`, `Fallback`, `Acceptable`, `Promise`, and all existing public signatures. The affected instance methods remain:

- `DoWithFallbackCtx(ctx context.Context, req func() error, fallback Fallback) error`
- `DoWithFallbackAcceptableCtx(ctx context.Context, req func() error, fallback Fallback, acceptable Acceptable) error`

Their package-level counterparts retain `name string` immediately after `ctx`. `Fallback` remains `func(err error) error`, and `Acceptable` remains `func(err error) bool`. No new exported helper, callback type, or interface method is required.

Retain the exact constructor `func NopBreaker() Breaker`, its full existing interface, and `NoBreakerFor(name string)` disabling behavior. Outside the specified context-recovery exceptions, a no-operation breaker executes requests directly, propagates their results, ignores acceptable predicates and fallback callbacks, and does not begin rejecting requests because of failure history.

Admission-rejection fallback handling remains separate from in-flight recovery. When an ordinary or named breaker rejects an active-context operation, skip request and acceptable callbacks and invoke a supplied fallback exactly once with the original `ErrServiceUnavailable` rejection. Preserve the fallback result’s identity, including nil and wrapped errors. If fallback itself completes the context, do not invoke it again or reinterpret its result as an interrupted request. Without fallback, retain the existing rejection result.

Named-breaker lookup, registration, naming, and disabling remain compatible with existing APIs. The completed-at-entry and in-flight recovery contracts apply to both named convenience functions as well as both ordinary and no-operation method families.
