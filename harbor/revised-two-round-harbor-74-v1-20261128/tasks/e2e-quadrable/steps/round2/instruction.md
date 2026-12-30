## Task Description

Complete Quadrable’s original garbage-collection functionality, deferred from round one, and simplify its public iterator positioning API to sequential full-tree scans.

These are separate changes: round one omitted garbage reclamation, which must now be implemented; arbitrary-target positioning through `Quadrable::iterate` must now be retired. Keep Quadrable a header-only C++17 library backed by LMDB, and preserve all other original requirements.

## Requirement Changes

**Restore garbage collection.** Implement `Quadrable::GarbageCollector<Set>` as real mark-and-sweep functionality, replacing any inert scaffolding:

- `markAllHeads` protects every node reachable from every named head.
- `markTree` additionally protects the specified root and its reachable descendants, including historical roots no longer referenced by a named head.
- `sweep` enumerates stored leaf and interior nodes, identifies unmarked candidates, and optionally applies the caller’s selection predicate. Invoke the predicate only for unmarked candidates; `true` selects a candidate and `false` excludes it. Return the total number of stored nodes examined and the number selected as garbage. Without a predicate, select all unmarked candidates.
- Sweeping alone must not delete nodes. `deleteNodes` removes the selected garbage while leaving marked and excluded nodes intact.
- When key tracking is enabled, deleting a selected leaf must also remove its tracked original-key record. Preserve the tracked records of protected or excluded leaves.

Garbage collection must work with ordinary updates, multiple named heads, explicit historical roots and subsequent reads. Do not make collection mandatory during normal store operations. Use a fresh collector for each independent collection lifecycle; no new reset or collector-reuse semantics are required.

**Retire arbitrary-target public iterator positioning.** For `Quadrable::iterate(lmdb::txn &, const Key &, bool)`:

- With `reverse == false`, accept only `Key::null()`.
- With `reverse == true`, accept only `Key::max()`.
- Reject every other target with `std::runtime_error`, on populated and empty trees alike. This includes the opposite direction’s sentinel.

The retired behavior includes exact-match positioning, forward ceiling and reverse floor selection for absent targets, and directional exhaustion from arbitrary targets. Do not substitute an exhausted iterator for rejection. Keep the method callable and source-compatible, with its original return type and default direction. No particular exception message is required.

## Features to Preserve

Canonical calls must still scan the entire current tree:

- `iterate(txn, Key::null(), false)` visits every leaf in ascending key-hash order.
- `iterate(txn, Key::max(), true)` visits every leaf in descending key-hash order.
- On an empty tree, both canonical calls succeed and immediately report `atEnd()`.

Preserve `get()`, `next()` and exhaustion behavior. Ordering remains lexicographic order of the complete 32-byte leaf key hash, not order of original keys.

Keep point reads available independently of iterator positioning. In particular, `getRaw` must still return `true` and supply the stored value on a hit, and return `false` on a miss; this change adds no requirement for the output value after a miss.

Preserve all other original functionality and public interfaces, including keys, LMDB initialization and storage layout, updates, persistent named heads and forks, deterministic roots, proofs, synchronization, diffing, MemStore, transport and utilities. Garbage collection must not disturb protected trees, their roots or their readable values.

## API Contract

Apply the scan-only restriction at the public `Quadrable::iterate` entry point. Compare the complete target key with the appropriate directional sentinel. Rejected calls must not return an iterator or change persistent data, the selected head or its root. This retirement does not extend to direct `Iterator` construction, saved-iterator restoration, point reads or other APIs, and imposes no internal-call restrictions.

Retain `Iterator iterate(lmdb::txn &txn, const Key &target, bool reverse = false)` with the acceptance and rejection rules above.

Restore the original garbage-collector API:

- Template parameter: `typename Set = std::set<uint64_t>`.
- Constructor: `GarbageCollector(Quadrable &db)`.
- Public nested type: `Quadrable::GarbageCollector<Set>::GCStats`, containing `uint64_t total = 0` and `uint64_t garbage = 0`. This type must also be available for custom `Set` instantiations.
- `void markAllHeads(lmdb::txn &txn)`.
- `void markTree(lmdb::txn &txn, uint64_t rootNodeId)`.
- `GCStats sweep(lmdb::txn &txn, std::optional<std::function<bool(uint64_t)>> cb = std::nullopt)`.
- `void deleteNodes(lmdb::txn &txn)`.

The sweep predicate receives the candidate node ID. `sweep` returns the public nested `GCStats` type, with `total` counting all stored leaf and interior nodes examined and `garbage` counting selected unmarked nodes. Marking and sweeping must remain separate from deletion. Only arbitrary-target positioning through the public `iterate` method is retired; the deferred original garbage-collection functionality must be fully implemented in this round.
