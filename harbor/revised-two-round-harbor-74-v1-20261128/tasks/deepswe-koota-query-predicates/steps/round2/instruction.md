## Task Description
Extend Koota’s first-round value-based query predicates with deferred dependency re-evaluation during `updateEach`, while retiring predicate operands in the five modifier forms described below.

The first round implemented predicate construction, reactive direct filtering, modifier composition, and public exports, but deliberately omitted dependency-change batching during `updateEach` and its implementation. Implement that original requirement now. This addition is separate from the modifier functionality being removed: direct predicates remain supported.

Keep the existing public API usable and preserve unrelated query behavior. Work on a new branch from main and commit your changes when finished.

## Requirement Changes
1. Retire predicate negation. Previously, `Not(predicate)` matched entities missing a dependency or failing the predicate, optionally restricted by other required traits. Both `world.query(Not(predicate))` and `world.query(DataTrait, Not(predicate))` must now synchronously throw an ordinary JavaScript `Error`.
2. Retire predicate operands in trait unions. `world.query(Or(predicate, OrdinaryTrait))` must synchronously throw `Error` instead of computing the union, ignoring the predicate, or returning an empty result.
3. Retire predicate Added tracking. `world.query(Added(predicate))`, where `Added` is produced by `createAdded()`, must synchronously throw `Error` instead of tracking initial matches or subsequent entries.
4. Retire predicate Removed tracking. `world.query(Removed(predicate))`, where `Removed` is produced by `createRemoved()`, must synchronously throw `Error` instead of tracking predicate failure or dependency loss.
5. Retire predicate Changed tracking. `world.query(Changed(predicate))`, where `Changed` is produced by `createChanged()`, must synchronously throw `Error` instead of tracking truthiness transitions.

Rejection may occur while constructing an unsupported modifier or query reference, or when executing the query. There is no required error message, new exception subclass, or prescribed validation location. The public producers must remain available; missing exports, import failures, and build failures do not satisfy this contract. The query-reference route must not bypass retirement: `world.query(createQuery(Changed(predicate)))` must also reject.

Add the deferred original requirement: dependency changes during `updateEach` defer predicate re-evaluation until iteration completes. This applies to explicit dependency `set` operations, dependency additions and removals, and tracked writes through selected dependency data in the callback tuple. Existing predicate-query membership changes caused by those dependency operations must also wait until completion. Afterward, re-evaluate using the final dependency state rather than exposing intermediate states from the iteration.

The deferred behavior must work for SoA and AoS dependency data, multiple ordered dependencies, and direct predicates combined with relation constraints. Adding the final missing dependency admits an entity only if the predicate and the remaining query conditions pass; removing a dependency excludes the entity after completion. Explicit dependency writes inside a relation-only `updateEach` must also defer re-evaluation even though its callback has no data stores, for all existing `changeDetection` modes: `auto`, `always`, and `never`. Explicit dependency writes outside iteration retain immediate re-evaluation.

For predicate-bearing queries with selected data, an unchanged callback snapshot must not overwrite an explicit dependency `set` performed inside the callback.

Do not expand the removal scope beyond the predicate-modifier behavior above. In particular, ordinary trait modifiers and direct predicates remain supported.

## Features to Preserve
- Keep `createPredicate`, `Not`, `Or`, `createAdded`, `createRemoved`, `createChanged`, and `createQuery` publicly available.
- Preserve predicate construction from ordered data-trait dependencies. The predicate callback receives one array containing each dependency’s data in declaration order. Separate construction calls produce distinct predicate instances. Ordinary object-schema traits, AoS traits, and constant predicate callbacks remain supported. Tags and relations remain invalid dependencies and must throw.
- Preserve direct predicate queries, both alone and alongside ordinary required traits, other direct predicates, and relation pairs. Top-level conditions are conjunctive: entities must have every predicate dependency, satisfy every direct predicate, and meet all other query conditions.
- Preserve direct-query updates after dependency value changes, object-form and callback-form `set`, dependency gain and loss, spawning, destruction, and world reset. Adding a dependency with failing data must not admit an entity. A passing-to-passing update must not lose a valid match. Unchanged state must retain the same matching entities, without requiring the same result object.
- Preserve ordinary required-trait conjunctions. Adding or removing a required trait that is not a predicate dependency must update membership, including during `updateEach`; predicate filtering still applies. Conversely, adding a satisfying predicate dependency must not bypass a missing ordinary required trait.
- Preserve relation restrictions initially and after dependency changes. Satisfying a predicate must not admit an entity that fails the query’s relation constraints.
- Preserve callback tuples and iteration behavior. Predicates contribute no tuple elements; tuples contain only explicitly selected data traits. Predicate-only queries have empty tuples. Callback entity and index arguments, selected data access, and fluent result returns remain intact.
- Preserve ordinary `Not(Trait)`, `Or(TraitA, TraitB)`, `Added(Trait)`, `Removed(Trait)`, and `Changed(Trait)` behavior, including ordinary unions of tracking modifiers and their existing result-consumption behavior.
- Preserve ordinary trait trackers combined with direct predicates. Actual ordinary events must remain reportable when the predicate passes, including events triggered during `updateEach`; entities failing the predicate must remain excluded. Changing, adding, or removing only a predicate dependency must not manufacture an unrelated ordinary Added, Removed, or Changed event. Once a reported ordinary event is consumed, a dependency update alone must not recreate it.
- Preserve query references containing supported direct predicates and their reactive membership updates. Do not impose a new cache layout, predicate identifier scheme, or query/result object-identity requirement.

Dependency deferral is not a global freeze of unrelated query behavior. In particular, ordinary required nondependency-trait membership changes must remain observable during iteration.

## API Contract
`createPredicate<T extends Trait[]>(deps: [...T], fn: (data: any[]) => boolean): Predicate` accepts ordered data-trait dependencies and a callback receiving their data as one array. It returns a distinct predicate instance on each call. Invalid tag or relation dependencies throw, with no exact error-message requirement. No internal predicate layout or identifier scheme is prescribed.

Supported direct forms include `world.query(predicate)`, `world.query(DataTrait, predicate)`, conjunctions of direct predicates, and direct predicates combined with relation pairs. Membership requires all dependencies, passing predicates, and the other query conditions. Queries remain reactive under the preserved lifecycle operations, subject to the new `updateEach` dependency-deferral boundary.

`createQuery<T extends QueryParameter[]>(...parameters: T): Query<T>` remains available, and `world.query(queryReference)` must preserve supported direct-query behavior. An unsupported predicate-modifier expression cannot become executable merely by placing it in a query reference. Validation may reject before the reference is returned or when it is executed.

For the retired modifier expressions, the observable outcome is synchronous `Error` rejection, not successful execution, silent operand removal, or an empty result. Intermediate unsupported modifiers do not have to construct successfully. No exact error text or particular internal validation strategy is required.

`QueryResult.readEach(callback)` and `QueryResult.updateEach(callback, options?)` retain callbacks receiving `(dataTuple, entity, index)` and return the result on which they were called. Predicates add no callback data. `updateEach` must complete the current traversal without dependency-triggered predicate re-evaluation or corresponding changes to existing predicate-query membership during that traversal. Once iteration finishes, membership must reflect the final dependency state and all remaining query constraints. This timing contract does not require an exact number of evaluations or a particular queue implementation.

Explicit dependency writes during iteration must honor this deferral even when the iterated query selects no data stores, including relation-only queries under `auto`, `always`, and `never`. Tracked callback-tuple writes must retain the existing change-detection semantics while applying the same deferred predicate boundary. Unchanged callback snapshots in predicate-bearing selected queries must not undo explicit dependency writes made by the callback. Outside iteration, dependency writes continue to update direct predicate membership immediately.
