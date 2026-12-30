## Task Description

Retire the virtual transport’s built-in consumer lifecycle history while preserving consumer management and scheduling. Keep `Channel.consumer_events(queue=None, event_type=None)` as a compatibility method returning an empty Python list, and keep `Channel.clear_consumer_events()` callable without restoring history. This change does not remove single-active-consumer (SAC) support, consumer priority, shared registration, cancellation notifications, or current-state inspection.

The relevant implementation is in `kombu/transport/virtual/base.py`, with transport integration in `kombu/transport/memory.py`, `kombu/transport/filesystem.py`, and `kombu/transport/pyro.py`. Preserve high-level integration through `kombu/entity.py` and `kombu/messaging.py`. No private history helper, attribute, import alias, or backing container is required to remain.

## Requirement Changes

Remove observable lifecycle-history recording and accumulation. Registration, explicit cancellation, initial SAC election, priority-driven preemption, and standby promotion must not expose historical records. This applies across multiple queues and cooperating channels, including cancellation and promotion caused by channel closure.

All supported history queries must return `[]`: unfiltered queries, queue-filtered queries, event-type-filtered queries, and combined queue/type queries. Preserve the `queue` and `event_type` arguments and support for the lifecycle names `registered`, `activated`, `demoted`, `cancelled`, and `promoted`. Do not introduce filter-validation rules or new exact error-message requirements.

`clear_consumer_events()` must complete normally before or after lifecycle operations. Subsequent operations must not repopulate observable history. Clearing must not remove registrations, alter active or standby selection, change channel ownership, trigger cancellation notifications, or disable delivery. Its return value is unspecified.

Do not obtain empty history by suppressing registration, dispatch, cancellation, callbacks, election, promotion, or current-state updates. Publication, acknowledgements, cleanup, and existing transport API boundaries remain unchanged.

## Features to Preserve

Ordinary consumers use `x-priority`, defaulting to `0`. Registrations are ordered by descending priority, with registration order preserved for equal priorities. Delivery selects the highest-priority consumer whose channel can consume. When a preferred channel’s prefetch window is full, delivery can fall through to a lower-priority consumer on another channel. Cancelling a preferred consumer leaves the remaining consumers usable.

SAC is enabled by `x-single-active-consumer`. Only the active consumer receives messages. The first registration initially becomes active; a higher-priority newcomer preempts the active consumer and notifies it, while an equal-priority newcomer does not preempt or notify it. Cancelling the active consumer or closing its channel promotes the highest-priority surviving standby, including one on another channel of the same connection. Redeclaration without the SAC argument must not remove SAC status. Ordinary and SAC queues remain independent.

Consumer state remains shared through `BrokerState`. Delivery must dispatch to the currently selected consumer rather than merely use the last registered callback. Explicit cancellation and channel closure retain cancellation notifications with the affected consumer tag. Queue deletion notifies every consumer with a registered callback exactly once while the queue still exists, then removes its consumer state. Relative notification order and intermediate unregistration order are unspecified. Missing cancellation callbacks remain supported. Outside queue deletion, callback exceptions must not propagate. Queue-deletion callback-error propagation is unspecified; it must not prevent remaining notifications and cleanup.

Preserve Queue/Consumer priority and SAC configuration through actual message delivery, as well as cancellation callback isolation and activity inspection. Newly created memory, filesystem, and Pyro transports using class-level global state must not expose stale consumer registrations from earlier transport instances.

Existing virtual limitations remain: flow control, `basic_recover(requeue=False)`, and exchange-to-exchange binding are unsupported and raise `NotImplementedError`. `basic_get` on an empty queue returns `None`. Do not expand transport capabilities as part of this retirement.

## API Contract

`Channel.consumer_events(queue=None, event_type=None)` retains both `None` defaults and returns an empty Python list initially and after lifecycle operations, clearing, cross-channel transitions, and closure. Supported queries must also complete normally on the closed channel after closure. `Channel.clear_consumer_events()` accepts no additional arguments and completes normally without re-enabling history.

Retain `basic_consume(queue, no_ack, callback, consumer_tag, **kwargs)`, `basic_cancel(consumer_tag)`, `basic_qos(prefetch_size=0, prefetch_count=0, apply_global=False)`, `close()`, and `queue_delete` with their existing scheduling, notification, acknowledgement, and cleanup semantics. No new return-value guarantees are added to these operations.

Preserve the current-state inspection interfaces and their existing boundaries:

- `consumer_info(queue=None)` returns records containing exactly `queue`, `consumer_tag`, `priority`, and `is_active`, ordered by priority within each queue with stable registration-order ties. It exposes shared registrations, not just those owned by the querying channel.
- `get_consumer_count(queue=None)` returns the queue-specific or total registration count. `get_active_consumer(queue)` returns the active tag, or `None` when none exists; for ordinary queues it identifies the highest-priority consumer.
- `get_sac_status(queue)` returns `queue`, `active`, `standby`, and `consumer_count` for SAC queues, and `None` for non-SAC queues. `get_standby_consumers(queue)` returns standby tags, excluding the active tag, and returns an empty list for non-SAC queues. `is_single_active_consumer(queue)` retains its Boolean SAC-status semantics.
- `get_consumer_priority(consumer_tag)` reports an owned tag’s priority and returns `None` for an unknown tag. Results for registered foreign-channel tags are unspecified.
- `list_consumers()` retains channel-owned scope and the same record fields as `consumer_info`. `consumer_tags` remains a sorted, channel-owned list.
- `consumer_priority_map(queue)` returns a tag-to-priority dictionary, empty when no consumers are registered for that queue. `consumer_registry_snapshot()` returns a dictionary keyed by queue, containing complete records with exactly `consumer_tag`, `priority`, and `is_active`. Preserve record contents and cardinality; multi-consumer snapshot list presentation order is unspecified. Empty registry inspection returns the existing empty list or dictionary as appropriate.

Inspection must reflect registration, cancellation, promotion, and closure. Preserve sole ordinary-consumer activity and SAC active/standby distinctions without adding a new activity-value guarantee for lower-priority ordinary consumers.

`promote_consumer(queue, consumer_tag)` switches a SAC queue to the specified registered consumer and directs delivery to it. It returns `True` when promotion occurs and `False` for an already-active tag or non-SAC queue. Notification during manual promotion is unspecified; notifications for priority preemption, explicit cancellation, closure, and deletion remain required.

`Consumer` retains `on_cancel=None`, an initially empty independently maintained `cancel_notify_callbacks` list, and `on_cancel_notify(callback)`, which appends and returns `self`. Preserve `consuming_from`, `consuming_from_sac`, `is_active_on`, and `active_consumer_tags`. Report correct tag identities for sole ordinary and active SAC consumers. A registered SAC standby remains consuming but inactive until promoted. Explicit cancellation leaves `active_consumer_tags` empty and `is_active_on` false. No concrete list-versus-tuple representation is required for `active_consumer_tags`, nor is standby-tag inclusion before promotion prescribed.

Preserve `Queue.is_single_active_consumer`, `Queue.consumer_priority` with default `0`, and `with_consumer_priority`, `with_single_active_consumer`, and `with_priority_and_sac`. Helper priority defaults remain `0` and durability defaults remain `True`. Preserve supported forwarding of name, exchange, routing key, durability, and custom queue/consumer arguments while setting the relevant SAC and priority options. No additional positional-layout or argument-mutation guarantees are introduced.
