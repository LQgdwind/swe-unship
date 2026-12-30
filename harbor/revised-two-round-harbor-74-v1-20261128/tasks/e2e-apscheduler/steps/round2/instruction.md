## Task Description

Restore the deferred `OrTrigger(triggers)` scheduling behavior in `apscheduler.triggers.combining`, and retire comma-separated cron-field alternatives from the public construction APIs of `apscheduler.triggers.cron.CronTrigger`, including `CronTrigger.from_crontab()`.

`OrTrigger` must merge child trigger sequences chronologically, firing at every distinct fire time produced by any child. The cron change is a focused construction-time capability removal, not a scheduler redesign. Preserve supported list-free cron expressions, stateful scheduling, child triggers, and `AndTrigger`.

## Requirement Changes

Round one omitted the original `OrTrigger` scheduling requirement and its implementation. Implement that functionality in this round:

- Merge fire times from the supplied child triggers in chronological order, regardless of child ordering.
- Return coincident child fire times only once and advance the coincident children together.
- Continue producing occurrences while any child has future occurrences, even after other children are exhausted.
- Return `None` when no child can produce another occurrence.
- Support composition with the retained child trigger types, including list-free cron triggers.

This restoration is separate from the cron retirement below.

The `CronTrigger` constructor must raise `ValueError` during construction whenever a comma-bearing string is supplied to any of `year`, `month`, `day`, `week`, `day_of_week`, `hour`, `minute`, or `second`. Rejection must not be deferred until the first `next()` call. No particular error message is required.

Apply the same rejection rule during `CronTrigger.from_crontab()` when any of its five field positions contains a comma, whether one or multiple positions contain commas. Keep the factory available.

Whitespace does not exempt comma-bearing input from rejection. This includes whitespace around constructor alternatives or around the entire crontab expression. Empty alternatives, repeated separators, and otherwise invalid branches must also raise `ValueError`. Do not silently choose a branch, normalize alternatives into a supported expression, or merge them into an accepted schedule.

The retirement concerns public construction inputs. It does not prescribe private helper APIs, internal field representations, or a serialized-state layout, and it does not introduce a separate rejection requirement for historical serialized representations. Leave unrelated non-comma validation behavior unchanged.

## Features to Preserve

Retain the following list-free cron behavior through the public APIs:

- Integer scalar matching and intersection of configured field constraints.
- Wildcard matching, individual ascending numeric ranges, wildcard steps, and steps bounded by an individual numeric range. Iteration must progress through matching members and roll over calendar boundaries appropriately.
- Lowercase English weekday abbreviations from `mon` through `sun`, and individual ascending named-weekday ranges. Range endpoints remain included; iteration skips weekdays outside the range and continues into subsequent weeks.
- The Monday=0 convention for numeric weekday scalars and ascending numeric weekday ranges in both the constructor and factory. Sunday is 6; the factory must not use a different weekday numbering convention.
- Matching-start eligibility, inclusive end bounds, and exhaustion. An occurrence matching `start_time` is eligible; a matching occurrence exactly at `end_time` is returned, and an occurrence beyond it is not.

Preserve stateful JSON round-trips for list-free cron triggers and interval triggers. Serializing an already advanced trigger must retain its concrete trigger type and cursor, so that the original and restored triggers produce the same remaining occurrences and exhaustion behavior. Keep JSON serialization usable for scheduler event objects as well.

Preserve `AndTrigger` agreement within its configured threshold, exact agreement when the threshold is zero, and exhaustion when the children can no longer agree. Keep its existing bounded-search behavior.

Keep the remaining original scheduler requirements intact, including:

- Calendar-aware interval scheduling with the configured wall-clock time and timezone, additive interval components, and skipping invalid calendar dates rather than clamping them.
- Async scheduler operations under both asyncio and Trio, including schedule management, background startup, job execution, results, and exception propagation.
- Forward-looking event subscriptions. Context entry initializes the scheduler without starting its loop; `SchedulerStarted` is emitted when `start_in_background()` starts it, and `SchedulerStopped` is emitted when it stops.
- Schedule-lifecycle events exposing the affected identifier as `schedule_id`. Jobs originating from schedules retain that identifier in `JobReleased`, including error outcomes; jobs without a source schedule use `None`.
- Synchronous jobs configured for the threadpool executor running outside the event-loop thread.

All other original requirements outside the explicit cron retirement remain in force. Keep the project installable offline through `setup.sh`, using the available dependencies without downloading packages.

## API Contract

- `apscheduler.triggers.combining.OrTrigger(triggers)` accepts the original list of child triggers. Its no-argument `next() -> datetime | None` advances the merged chronological sequence, coalesces coincident occurrences, and returns `None` after all children are exhausted.
- `apscheduler.triggers.cron.CronTrigger` retains the keyword arguments `year`, `month`, `day`, `week`, `day_of_week`, `hour`, `minute`, `second`, `start_time`, `end_time`, and `timezone`. Cron fields retain their `int | str | None` input boundary and existing omitted-field behavior, except that comma-bearing strings now raise `ValueError` during construction.
- `CronTrigger.from_crontab(expr, *, start_time, end_time, timezone)` retains its existing calling convention. It parses five fields in minute, hour, day-of-month, month, day-of-week order. List-free expressions return a usable `CronTrigger`; comma-bearing fields raise `ValueError` during the factory call.
- Supported triggers remain stateful iterators with a no-argument `next() -> datetime | None` method. Calls advance their scheduling state.
- `apscheduler.serializers.json.JSONSerializer.serialize(obj)` returns bytes, and `deserialize(data)` restores supported objects with their scheduling state intact. No new private serialization format is required.
