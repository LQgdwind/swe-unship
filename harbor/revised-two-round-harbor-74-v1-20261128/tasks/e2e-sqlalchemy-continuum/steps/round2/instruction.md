## Task Description

Update SQLAlchemy-Continuum so audit history remains available for inspection while generated version objects can no longer replay historical state into operational data. Keep the public `version.revert()` method callable for compatibility, but retire successful replay through that method. Applications must perform approved data changes explicitly through ordinary SQLAlchemy operations rather than by applying an audit snapshot.

Also implement the original read-only point-in-time lookup requirement, which was deliberately deferred from round one. Round one required the auditing extension and successful replay but omitted `VersionClass.version_at`; this round adds that lookup and retires replay. These are separate changes: looking up a historical version must not restore it.

The retirement is limited to replay through generated version objects’ public `revert` method. It does not make version objects, live ORM objects, or ordinary SQLAlchemy operations immutable. Preserve all other original package behavior and public interfaces.

## Requirement Changes

**Implement deferred point-in-time lookup.** Provide the `VersionClass.version_at(session, primary_key_values, transaction_id)` classmethod on generated version classes. For the requested primary key, return the recorded version with the greatest transaction ID less than or equal to the target. Return `None` when the target precedes the first version or the key has no recorded history.

Support both `validity` and `subquery` strategies. Lookup must handle exact version boundaries, gaps between an entity’s version transactions, and targets later than its latest version. A matching DELETE snapshot remains a historical result; it must not be suppressed merely because its live parent no longer exists. Lookup is read-only: it must not replay a snapshot, recreate a deleted row, or otherwise change live data or recorded history.

**Retire successful replay.** Any otherwise-valid call to a generated version object’s `revert()` must raise the built-in `NotImplementedError`, without a required exception message. This applies under both strategies and covers:

- Restoring scalar values from INSERT or UPDATE snapshots, including a middle historical update.
- Resurrecting a deleted object from an earlier snapshot.
- Replaying a DELETE snapshot against a live row, including an independently inserted replacement with the same primary key.
- Reconciling one-to-many collections, including restoring earlier membership or removing later additions.
- Recursively replaying relationship graphs through supported dotted paths.
- Relinking scalar relationships.
- Replaying secondary-table many-to-many associations.

Calls with valid relationship names or supported paths must reach the retired-capability result, not be misclassified as unknown relationships.

**Reject without applying historical changes.** After a caller catches the rejection and commits, operational state and audit counts must remain unchanged by the attempted replay. Preserve row presence or absence, primary keys, scalar values, relevant foreign keys, relationship membership, secondary-table membership, involved entity-version counts, association-history counts where applicable, and transaction counts. Rejection must not leave partial scalar or relationship replay pending for that commit.

**Preserve the existing validation boundary.** An unknown top-level relationship name must still raise `ReverterException`, importable from `sqlalchemy_continuum.reverter`, before changing data. This remains distinct from rejecting an otherwise-valid replay request. No broader validation contract is added for malformed paths or unknown nested components.

The callable public method and this exception boundary are required; retaining an unused internal replay implementation, import alias, or source-only convenience attribute is not required. No universal prohibition on effect-free private computation is introduced.

## Features to Preserve

All original requirements other than successful public replay remain in force. This includes the package’s offline installation setup, top-level exports, versioning lifecycle hooks, generated mappings and schema, configuration options, column inclusion and exclusion, inheritance support, transactions, plugins, ordinary session integration, and savepoint behavior. Do not reduce these capabilities as a consequence of retiring replay.

In particular, preserve the following adjacent behavior:

- **Audit recording:** without plugins, committed INSERT, UPDATE, and DELETE operations record operation types `0`, `1`, and `2`. UPDATE rows contain complete versioned scalar snapshots, including unchanged fields. DELETE rows retain last-known values. No-op assignments remain non-changes. Existing plugin-specific recording behavior remains unchanged.
- **Historical relationship reads:** version objects continue to expose the relationship state associated with their historical transaction. Preserve related version identities, scalar values, and one-to-many and many-to-many membership across changes. Association-history rows continue to record the original foreign keys and insertion/removal operation types, even though association replay is retired.
- **History navigation:** preserve `previous` and `next` adjacency, `None` at the respective endpoints, and zero-based `index` under both strategies. These APIs must continue to work alongside the newly implemented point-in-time lookup.
- **Scalar inspection:** preserve `version.changeset` and its established field/value semantics for inserts and updates, including exclusion of internal versioning fields. Preserve `version.version_parent` resolving the current live parent while it exists and returning `None` after that parent has been deleted.

Recording, querying, navigating, and inspecting history must remain independent of successful replay. Normal SQLAlchemy writes remain available and continue to produce history according to the original contract.

## API Contract

- **`VersionClass.version_at(session, primary_key_values, transaction_id)`** is a classmethod on generated version classes. `session` is the SQLAlchemy session; `primary_key_values` maps the parent’s primary-key column names to their values; `transaction_id` is the target transaction. Return the matching mapped version object with the greatest transaction ID not exceeding the target, or `None` if no such version exists. Support both strategies, transaction gaps, exact boundaries, later targets, and DELETE snapshots. Returned objects retain their ordinary history-inspection interfaces. Lookup must not change live rows or audit history.
- **`version.revert(relations=None)`** remains callable. With no relationships or with otherwise-valid supported relationship requests, raise the built-in `NotImplementedError` instead of returning a successful replay result. Callers must not depend on an exception message. Apply the same retirement to scalar, deletion, resurrection, and relationship replay under both strategies, without the data or audit effects described above.
- **Unknown top-level relationship requests** raise `sqlalchemy_continuum.reverter.ReverterException` without changing data. Preserve that import path; do not substitute `NotImplementedError` for this existing validation error.
- **Existing inspection and recording APIs** retain their established return shapes and boundary behavior, including `obj.versions`, `version_class`, `count_versions`, operation types, snapshot fields, historical relationships, association records, `previous`, `next`, `index`, `changeset`, and `version_parent`. The default strategy remains `validity`, and `subquery` remains supported.

No additional input forms, optional parameters, exception-message guarantees, or implementation-specific attributes are required beyond the original contract and the changes above.
