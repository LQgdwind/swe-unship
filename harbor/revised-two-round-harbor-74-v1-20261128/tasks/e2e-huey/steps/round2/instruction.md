## Task Description

Update Huey, the lightweight Python task queue, to complete authenticated serialization and retire public error-callback attachment. The supplied implementation already supports ordinary serialization and compression, task execution, successful pipelines, results, scheduling, and retries. Authenticated signing was deferred and must now become functional. Separately, applications must manage recovery explicitly instead of attaching automatically dispatched fallback task graphs through `Task.error()`.

Implement both changes in the existing package while preserving its other functionality and public interfaces. The environment is offline; use the installed dependencies rather than downloading packages.

## Requirement Changes

Implement authenticated serialization in `huey.serializer.SignedSerializer`. Use HMAC with the 256-bit SHA-2 hash algorithm. Preserve the constructor's secret and salt inputs and its ordinary serializer options, including pickle protocol, compression, compression level, and gzip versus zlib selection.

Valid authenticated payloads must round-trip successfully. Changed payloads, missing authentication, authenticators using a different hash algorithm, and signatures produced with a different secret or salt must be rejected with `ValueError`. This applies to uncompressed and compressed payloads. Damaged compressed signed data must also raise `ValueError`, including when decompression itself fails.

Invalid authentication must not permit payload-driven deserialization effects. In particular, rejecting an unsigned payload or one authenticated for a different secret or salt must not execute embedded pickle reconstruction actions. Valid authenticated payloads must remain usable; rejecting every input is not sufficient. This is an observable authentication and side-effect boundary, not a restriction on effect-free private computation.

Signing must work end-to-end when a `SignedSerializer` is assigned as a Huey instance's serializer. Both queued task messages and stored results must use authenticated serialization. Normal enqueue, dequeue, execution, and result retrieval must work with signing, including compression. Tampered queued messages and tampered stored results must be rejected with `ValueError` when consumed through their public APIs.

Retire attachment through `Task.error(handler_wrapper, *args)`. Keep the operation callable on tasks obtained through the existing public task-producing APIs, including `TaskWrapper.s()`, but make attachment raise the built-in `NotImplementedError` synchronously. This replaces successful attachment, automatic recovery dispatch, and construction of nested error-handler chains through that boundary.

Rejection must not execute the primary task or handler, enqueue work, or damage the task's retained behavior. It must be non-destructive for standalone tasks and existing success-pipeline heads. Repeated rejected attempts must remain harmless. After rejection, ordinary execution, further success-pipeline construction, immediate execution, and configured retries must still work.

Do not introduce a replacement callback API, require migration of serialized messages, or impose a particular private task-field representation. Do not retire additional task-construction APIs or unrelated functionality.

## Features to Preserve

Preserve existing behavior outside these two changes, including the following adjacent boundaries:

- Ordinary asynchronous invocation enqueues a task and returns a result handle with the corresponding task ID. Dequeue and execution update queue and result-store state normally. Default result retrieval removes the stored entry, but the same `Result` retains its cached value for subsequent `get()` and callable access until reset.
- Success pipelines retain ordered execution and result propagation. Scalar returns become the next task's first positional argument, tuples are unpacked as positional arguments, and dictionaries are merged into keyword arguments. Pipeline results remain available through `ResultGroup`.
- An ordinary task failure stops its downstream success pipeline, stores the task error, and makes result access raise `TaskException`. If an earlier pipeline stage succeeded before a later stage failed, its successful result remains available. A failed task without retries must not unexpectedly leave downstream work queued.
- Configured retries remain operational after rejected callback attachment. A plain exception with zero retry delay re-enqueues the task on the main queue; a positive delay places it in the schedule with the same task ID and an appropriate future ETA. Retry accounting and eventual successful result retrieval must remain intact.
- Ordinary failure reporting remains intact, including error signals and post-execution hooks receiving the task, exception, and appropriate result value. Retiring callback attachment does not retire these reporting mechanisms.
- Immediate mode still executes task bodies before wrapper invocation returns, leaves no pending main-queue work, returns successful values through result handles, and exposes failed tasks through `TaskException` on result access.

Also preserve ordinary serialization and compression independently of signing. Compression must retain its actual byte-stream effects, including distinct gzip and zlib formats and reduced output size for suitably compressible data. Keep the existing storage backends, priorities, scheduling and expiry, periodic tasks and cron validation, revocation, locking, context tasks, hooks and signals, result controls, consumer behavior, and optional integrations working with their existing semantics. Preserve `None` result handling, result caching and reset, blocking retrieval and timeouts, rescheduling, mapping, and result-group behavior.

## API Contract

- `SignedSerializer(secret, salt='huey', **serializer_kwargs)` retains its constructor and serializer interface. `serialize(obj)` returns authenticated bytes; `deserialize(data)` returns the original object only for valid authenticated input and raises `ValueError` for the invalid-input conditions above. Retain existing configuration validation for secret, salt, and serializer options.
- `Serializer` retains its ordinary serialization and compression behavior. Adding authentication must not make unsigned ordinary serialization unusable through this separate class.
- A Huey instance configured with `SignedSerializer` must authenticate both task messages and stored results through the normal queue and result APIs.
- `TaskWrapper.s(*args, **kwargs)` continues to construct a task without enqueueing it. `Task.error(handler_wrapper, *args)` remains present but synchronously raises `NotImplementedError` without the execution, enqueueing, or destructive effects described above.
- `Task.then(...)`, wrapper invocation, `enqueue`, `dequeue`, `execute`, scheduling, `Result.get()`, callable result access, and `ResultGroup` retain their existing contracts. Callback retirement must not change ordinary failure storage, success continuation, retry routing, or immediate-mode behavior.
