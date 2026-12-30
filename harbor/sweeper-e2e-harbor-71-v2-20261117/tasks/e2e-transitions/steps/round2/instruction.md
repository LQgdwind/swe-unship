## Task Description

Require explicit registration of state entry and exit callbacks in `transitions`. Application methods must not become lifecycle subscriptions merely because their names match `on_enter_<state>` or `on_exit_<state>`. This prevents accidental side effects and makes lifecycle subscriptions visible in machine configuration.

Apply this change to `Machine`, `HierarchicalMachine`, `AsyncMachine`, and `HierarchicalAsyncMachine`, including qualified nested-state names. This is a removal of automatic lifecycle callback discovery, not a removal of callbacks, model management, hierarchical states, asynchronous execution, or queued processing.

## Requirement Changes

State/model binding must no longer implicitly register matching entry or exit methods. This applies during initial construction, when adding states to a machine with attached models, and when attaching models after states and transitions have been configured. Both source-state exit and destination-state entry discovery are retired.

- A matching method name alone must neither invoke the method nor cause a configuration error. Otherwise valid transitions must still complete and reach their configured destinations.
- Nested parent and child methods, including qualified asynchronous entry and exit methods, must not run solely because their names match lifecycle conventions.
- Do not substitute another implicit subscription mechanism for name-based discovery.
- An unregistered entry method must not initiate additional events as an incidental consequence of entering a state. In queued mode, a transition therefore stops at its configured destination unless an actually registered callback or other explicit application action initiates another event.
- Do not delete, replace, or disable the matching application methods. They remain directly callable before and after transitions, with their original effects; asynchronous methods remain directly awaitable.

Explicitly registering a matching method name through `on_enter` or `on_exit` must continue to work. Removing discovery must not introduce duplicate execution of such registrations. The scope of this deletion is entry/exit discovery; final-state handling and other callback facilities are not being retired.

## Features to Preserve

Preserve explicit lifecycle callbacks supplied through state configuration, state dictionaries, and public mutable `State.on_enter` and `State.on_exit` lists. Callback strings must still resolve against the participating model, and direct callable callbacks appended after state creation must still execute. Preserve explicit callbacks on dynamically added states and on models attached after machine construction. Newly attached models must remain present in `machine.models`, with usable triggers and state storage.

Maintain callback sequencing for successful transitions: machine preparation, transition preparation, conditions, machine-level before callbacks, transition-level before callbacks, source exit, destination entry, transition-level after callbacks, machine-level after callbacks, and event finalization. For a synchronous transition into a final state, `on_final` runs immediately after destination entry and before after callbacks. Explicit asynchronous callbacks must finish in the corresponding phase order before the awaited trigger returns. Registering a callback both globally and per transition continues to execute both registrations.

With `queued=True`, events initiated inside explicitly registered callbacks must still be processed sequentially, including chains that advance beyond the first destination. Preserve existing asynchronous queued workflows and per-model queue behavior.

Explicit hierarchical callbacks must retain their transition boundaries. Moving between sibling substates invokes child exit and entry callbacks without exiting or re-entering their shared parent. Leaving the parent invokes its configured exit callback. Parent-level transitions remain applicable from children. Explicit asynchronous nested exit and entry callbacks must remain awaited.

Preserve existing adjacent APIs and their established behavior: conditions and `unless`, transition introspection and customization, wildcard/reflexive/internal/ordered transitions, model addition and removal, multiple models and dispatch, customized state attributes, and model-override binding rules. Preserve enum states, nested initial-state selection, ancestry checks, programmatic child-state construction, state-local transitions, custom separators, blueprint reuse and cascading remaps. Parallel states must retain branch advancement, reflexive isolation, nested state-value structure, and all-children-final notification boundaries.

Keep markup reconstruction and ordered state/nested-state representations working, including explicit callback names and auto-transition visibility controls. Retain existing locking and context-manager integration, factory combinations, functional independent pickle round trips, graph generation, and state-feature behavior for tags, volatile scopes, timeouts, retries, and accepted/error states. This change must not broaden or redesign those facilities.

## API Contract

Keep the public entry points `transitions.Machine`, `transitions.State`, `transitions.extensions.nesting.HierarchicalMachine`, and `transitions.extensions.asyncio.AsyncMachine` and `HierarchicalAsyncMachine` available with their existing constructor interfaces.

`State(name, on_enter=None, on_exit=None, ignore_invalid_triggers=None, final=False)` continues to expose mutable callback lists. Omitted lifecycle callbacks mean no lifecycle subscription; a conventionally named application method does not alter that result. Explicit name registrations execute once per registration in exit-before-entry order.

`add_state`/`add_states`, `add_transition`/`add_transitions`, and `add_model(model, initial=None)` remain usable without discovery. `add_model` uses the machine's configured initial state when its `initial` argument is omitted. `set_state(state, model=None)` continues to set state without firing callbacks.

Retain existing option defaults, including `send_event=False`, `queued=False`, `auto_transitions=True`, and `model_attribute='state'`. With `send_event=False`, trigger positional and keyword arguments are forwarded unchanged to explicitly registered callbacks, including transition-before and lifecycle callbacks that accept them. With `send_event=True`, retain `EventData` delivery and existing exception/finalization behavior.

Synchronous triggers retain their boolean result semantics; asynchronous triggers remain awaitable. Removing discovery must not change successful transition results or condition-blocked results. Queued triggers retain their existing queue-acceptance result behavior.

If an explicitly registered nested entry callback raises `RuntimeError` without an `on_exception` handler, propagate that exception and leave the model in the destination state already assigned before entry. The machine must remain usable: a public `set_state` reset followed by a transition into another nested branch must still succeed. No particular exception message or internal scope representation is required.
