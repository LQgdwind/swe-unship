## Task Description

Retire passive map-conflict collection while retaining silent CRDT resolution and strict conflict rejection. Continue accepting `new Y.Doc({ mapConflictPolicy: 'collect' })`; collect becomes a compatibility alias for allow rather than a reporting mode. Keep the public diagnostic methods available. This changes conflict-policy behavior, not the availability of attribute writes, shared types, subdocuments or document updates.

## Requirement Changes

Collect-policy local operations must complete normally without collecting conflicts or throwing a conflict exception. Within one transaction, assigning scalar A then B leaves B; setting then deleting an attribute leaves it absent; assigning two distinct Y.Type values leaves the second instance; assigning two distinct Y.Doc subdocument values leaves the second instance. Preserve replacement identity.

Merged V1 concurrent scalar assignments and seeded concurrent deletion/replacement updates must apply successfully to collect-policy documents. With identical initial state and updates, collect must agree with explicit allow and ordinary default-policy resolution. Empty diagnostics must not suppress writes or prevent update application. No separate collect-specific winner rule is introduced.

For collect-policy documents after these operations, getMapConflicts() returns an empty JavaScript array. getMapConflictSummary() returns an object with overall count zero, using count when defined and otherwise total. Its byType, byKey, byParent and bySource fields are present object-valued count maps with no enumerable entries. No particular diagnostic prototype, identity, mutability, clearing argument or internal representation is required.

## Features to Preserve

Explicit allow remains nonblocking with an empty getMapConflicts() array. Local overwrites retain the last scalar; merged writes apply using existing CRDT resolution. Ordinary default-policy writes and merges remain nonblocking and retain their existing observable CRDT outcomes. No particular default policy or default-policy diagnostic result is prescribed. No getMapConflictSummary() result or successful summary call is required for explicit allow or default-policy controls. No new invalid-policy validation rule is requested.

Preserve strict detection under error, including local scalar set-set, local set/delete, shared-Type replacement and subdocument replacement. Conflicts involving Yjs types or subdocuments retain the originally permitted ambiguous type or ambiguous boolean representation. Conflicting local operations throw MapConflictError with a conflicts array; no local rollback guarantee is added.

Preserve atomic rejection of merged conflicts across the original conflict categories. Rejection must not partially apply writes in the rejected update, including insertions, deletions or replacements. Previously absent attributes remain absent and existing state remains unchanged.

Preserve ordinary document and shared-data behavior outside retired collection, including attributes and synchronization, arrays, V1 compatibility, subdocuments, text insertion/deletion and the existing public update APIs. No unrelated shared-data semantic change is requested.

## API Contract

Continue accepting mapConflictPolicy values allow, collect and error through the Doc constructor. Use the existing Doc, Type, transact, get, setAttr, deleteAttr, getAttr, encodeStateAsUpdate, mergeUpdates and applyUpdate boundaries.

Strict errors retain nonempty conflicts arrays and the original structured report boundary. Each conflict includes key, parentId, type, source, a top-level message string, competing writes whose snapshot.summary values are nonempty strings, and a resolution object exposing winner, string-valued strategy and boolean deterministic. Source is local, remote or mixed. Reports identify the conflicting operation and parent, but no particular parent identifier or winner representation is prescribed. No exact message text, conflict ordering or additional winner-selection rule is introduced.

Retain the original task's requirement to work on a new branch from main and commit the implementation when done.