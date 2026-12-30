## Task Description

Retire automatic pre/post dependency execution from Invoke’s existing Executor. Automation systems that supply an explicit execution plan must be able to run that plan without silently invoking additional tasks from dependency declarations.

This is a capability removal, not a replacement task system. Keep dependency declarations valid and inspectable, while making task selection—not dependency metadata—determine which invocations execute. Preserve ordinary explicit execution, argument delivery, default deduplication, configuration propagation, and parser integration.

## Requirement Changes

`Executor.execute(*requests)` must execute only the selected invocations, subject to default argument-aware deduplication. It must not automatically traverse `Task.pre` or `Task.post`. Dependency metadata must add neither task executions nor entries to the returned execution mapping, and must not reorder the explicit plan. This applies equally to immediate and transitive declarations, shared dependencies, and parameterized declarations.

Apply this behavior consistently to:

- Registered task-name requests and `(task_name, kwargs_dict)` requests.
- Dotted task names and dotted tuple requests.
- Subcollection names that resolve to their default tasks.
- Root-default selection when `execute()` receives no requests and the root collection has a default.
- Parsed task names and keyword arguments converted into the existing supported request forms.

Tasks with dependency declarations must remain constructible and executable. Do not substitute rejection of declarations for removal of their automatic execution.

A task mentioned in either declaration direction remains executable when explicitly selected. Its execution position comes from the explicit request order, regardless of whether the metadata calls it a pre-task or post-task. Its arguments come from its explicit request, with omitted arguments using the task body’s defaults. Positional or keyword bindings stored in dependency Calls must not inject arguments into a separately selected invocation.

## Features to Preserve

Keep raw Tasks and Calls accepted in both `pre` and `post` declarations, including Calls with positional bindings, keyword bindings, or both. `Task.pre` and `Task.post` must continue exposing the supplied declarations before, during, and after selected execution. Preserve each represented task, its bindings, duplicate entries, and multi-element declaration order. An executing task must be able to inspect its own declarations. Do not temporarily clear, substitute, reorder, or otherwise semantically alter them while selected bodies run.

`call(task, *args, **kwargs)` must continue constructing a `Call` representing a deferred invocation without executing the task. Ordinary `Call.clone()` must produce a Call preserving the represented task and positional/keyword bindings. Both original Calls and clones remain usable as declaration metadata. Equivalent snapshots or clones of supplied declaration wrappers are acceptable; caller-owned wrapper identity and declaration-container identity are not required. This does not introduce a public Call value-equality requirement, prescribed storage fields, or an additional arbitrary-object deep-copy or copy-isolation guarantee.

Preserve the following explicit-execution behavior:

- Tuple requests deliver their keyword arguments, and omitted arguments retain body defaults.
- `Task.called` is initially `False` and becomes `True` after a successful invocation. Direct invocation with a `Context` remains supported.
- A selected invocation’s return value remains available in the execution mapping. Selected tasks with `autoprint=True` continue printing their return value to standard output.
- Identical named requests and identical tuple requests execute once by default. Requests resolving to the same task with different keyword arguments execute separately in request order; different tasks must not collapse merely because their arguments match. No configurable deduplication-switch requirement is added.

Keep root-default, dotted-task, and subcollection-default resolution. Deliver the selected task’s applicable collection configuration through its Context, including distinct configuration for tasks in different subcollections. Each selected invocation receives a fresh `Context`, while invocations within one execution share one execution-wide `Config`. Runtime writes made by an earlier task must remain visible inside later selected bodies and retain their precedence across configuration merges. An execution-wide clone of the constructor’s Config is acceptable if configuration values, layers, and mutation visibility are preserved. Omitting Executor configuration remains supported, with usable defaults including `run.echo=False`.

Existing task metadata and argument introspection, collection organization, parser behavior, configuration APIs, command execution, MockContext, Result, watchers, exceptions, loading, Program, convenience functions, and package installation remain unchanged outside this dependency-execution removal.

## API Contract

Use the existing production `Executor` entry point and retain the `task`, `Task`, `call`, `Call`, and `Executor` exports. Preserve `@task(pre=[...], post=[...])`, `Task.pre`, `Task.post`, and `Call.clone()` without prescribing private representations or exact reflection signatures.

`Executor.execute(*requests)` returns the existing dictionary execution mapping containing selected invocations’ return values, with no contributions from metadata-only tasks. This task does not prescribe mapping-key identity, retention of every result when the same task executes with different arguments, or a particular repeated-task overwrite policy. Return values are task-body results, not necessarily command `Result` instances.

Parser integration must continue to make parsed names and keyword arguments usable through supported task-name and tuple requests, including dotted selections. No new direct `ParserContext` request API or direct Call execution API is introduced.

Supported requests must not fail merely because the selected tasks contain dependency declarations. Preserve existing validation behavior at the existing API boundaries; this change introduces no new exception class or fixed error-message contract.
