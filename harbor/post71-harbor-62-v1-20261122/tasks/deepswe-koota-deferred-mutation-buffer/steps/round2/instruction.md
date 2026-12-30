## Task Description

Change Koota's entity reads to report committed ECS state rather than a speculative view of queued deferred commands. Keep `Entity.has` and `Entity.get` available, but remove their read-through projection of pending mutations. Applications that need to observe a queued batch must execute it through an existing execution trigger.

This is a visibility change, not a removal or redesign of deferred execution. Preserve `world.deferred`, batching during query iteration, command coalescing, relation operations, subscriptions, and independently executing nested query scopes. Do not make deferred commands execute immediately or make reads flush them.

## Requirement Changes

Until a pending batch executes, `Entity.has` and `Entity.get` must reflect committed presence and data:

- Queuing an ordinary-trait addition does not make an absent trait readable. `has` returns `false` and `get` returns `undefined` until execution.
- Queuing removal of a committed ordinary trait does not hide it. `has` remains `true`, and `get` continues returning its committed fields. After execution, the removed trait is absent and `get` returns `undefined`.
- Queued configurations do not replace committed ordinary-trait fields during reads, including when multiple replacement configurations are queued. Execution retains the existing last-value precedence.
- Queuing destruction of a live entity does not hide its committed traits or data. It remains present through `world.has` and matching queries until execution. Executed destruction removes it from the world and matching queries.
- A handle returned by `deferred.spawn` does not expose its uncommitted initial ordinary traits or subsequently queued ordinary-trait additions. Supported reads on that handle return `false` or `undefined`, rather than throwing or executing the spawn. After execution, its traits and configured values are readable through the existing committed initialization behavior.

Apply the same committed-state boundary to specific relation-pair membership. Pending relation additions remain absent; pending wildcard removal and `addExclusive` replacement leave committed pairs visible until execution. Once executed, membership reflects the resulting target set. For a data-bearing relation pair, a queued addition does not expose its configured data through `get`, and a queued removal does not hide its committed data. After execution, added pair data becomes readable and removed pair data returns `undefined`. This does not introduce new per-target storage or object-identity guarantees.

Reads must not execute pending mutations, update query membership, or deliver mutation notifications. Query membership remains committed, and ordinary-trait `readEach` continues returning committed fields while replacement values are queued. Pending additions, removals, spawns, destruction, and relation transformations remain unnotified until execution; reading while replacement values are pending must not generate change notifications.

The visibility rule also applies inside ordinary-trait `updateEach` callbacks and across nested scopes. An enclosing pending addition remains invisible during an inner callback and after inner exit. An inner pending addition remains invisible inside its callback, becomes committed after inner exit, and is readable while the enclosing addition remains pending. The enclosing addition becomes readable after outer exit, with inner execution notifications preceding outer execution notifications.

## Features to Preserve

Preserve deferred mutation execution and its existing adjacent behavior:

- Explicit `flush` executes queued mutations. Empty flushes and repeated flushes without new commands are harmless.
- Ordinary-trait coalescing retains later configured values and remove-then-add replacement. Preserve existing committed trait initialization for partial configurations. Adding then removing an initially absent trait leaves it absent and emits neither add nor remove notifications. Removing then re-adding a committed trait must not emit a removal notification solely for that canceled removal.
- Non-deferred `Entity.add`, `Entity.remove`, `Entity.set`, and `Entity.destroy`, and `World.add`, `World.remove`, and `World.set` on the world entity, execute pending commands targeting that entity before applying the immediate mutation. Queued state must already be committed, query-visible, and notified when the immediate operation's callback runs.
- Ordinary-trait `updateEach` scopes execute their batches on exit. Inner scopes commit independently without executing enclosing pending commands. Deferred spawns do not join the iteration that queued them, and deferred destruction must not corrupt that iteration.
- Preserve command ordering where commands are not coalesced, including notification order for separately queued spawns. Preserve final configured data in addition callbacks, per-entity query-add notification deduplication, and existing query-change detection behavior.
- Spawn followed by destruction in the same buffer cancels both and leaves no live entity or matching query result. Operations targeting already destroyed entities are silently skipped without add notifications. Destruction suppresses subsequent queued trait operations on that entity.
- Executed `addExclusive` replaces existing targets with the selected target, including for non-exclusive relations, and works when no target exists. Replacing an existing target reports the removed and added source-target pairs once each. Selecting the same committed target emits no additional add/remove notifications.
- Wildcard relation removal clears the relevant pairs and emits one removal notification per removed source-target pair, without adding a callback-order guarantee. Removing from an entity with no such pairs is harmless. A subsequent queued addition can retain or restore a selected target.
- Preserve existing `autoDestroy` cascades for source/orphan and target modes, deep chains, mixed modes, explicit-destruction coalescing, and deferred-spawn interactions, including nullification. Relations without cascading destruction must not destroy surviving sources when their target dies.

Keep unrelated entity, trait, query, relation, ordered-relation, world, action, and sparse-set APIs within their existing semantic boundaries.

## API Contract

Retain the existing public call forms of `Entity.has(traitOrPair)` and `Entity.get(traitOrPair)`. `has` returns a boolean; `get` retains its existing trait or relation-data return shape, with `undefined` for absent supported data. Supported pre-execution reads described above must not throw. No new guarantee is required for trait reads on a handle after destruction has executed.

Keep `world.deferred` with these methods and return types:

- `spawn(...traits: ConfigurableTrait[]): Entity`
- `destroy(entity: Entity): void`
- `add(entity: Entity, ...traits: ConfigurableTrait[]): void`
- `remove(entity: Entity, ...traits: (Trait | RelationPair)[]): void`
- `addExclusive(entity: Entity, relationPair: RelationPair): void`
- `flush(): void`

Preserve the existing public call forms and execution boundaries of these non-deferred mutators and `QueryResult.updateEach`. Reads must never trigger execution.

Deferred destruction of the world entity remains queueable without throwing, but throws an error when executed. No exact error message or specialized exception type is required. Internal projection helpers, unused import aliases, and command-buffer layout are not public compatibility requirements.
