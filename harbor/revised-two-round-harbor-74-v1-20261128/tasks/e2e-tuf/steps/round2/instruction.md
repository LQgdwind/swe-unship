## Task Description
Complete the second phase of the TUF package by implementing the verified local target-cache lookup deferred from round one and retiring automatic snapshot and timestamp publication from `tuf.repository.Repository`.

These are separate capabilities. Local target verification depends on target descriptors and local file handling, not repository publication. Repository applications must explicitly author snapshot and timestamp metadata and decide when to publish, propagate versions, force publication, or re-sign after key rotation. The base repository abstraction must continue to support metadata editing without supplying that publication policy.

The relevant production areas are `tuf/ngclient/updater.py` and `tuf/repository/_repository.py`. This change does not retire metadata signing, serialization, explicit repository authoring, or client security verification. No replacement publication API is required.

## Requirement Changes
Implement `Updater.find_cached_target(targetinfo, filepath=None) -> str | None`, the original local verified-cache lookup omitted from round one:

- Inspect the local file and return its path only if its length and every hash recorded in `targetinfo` match. Return `None` for a missing file or a length/hash mismatch. Matching length alone, or matching only one of several recorded hashes, is insufficient.
- When `filepath` is supplied, check that path rather than the default target location. An explicit filepath must work without a configured target directory.
- When `filepath` is omitted, use the same default local target location as `download_target`.
- Evaluate the current file contents on each call. A previously valid file must be rejected after corruption and recognized again after repair.

Keep `Repository.do_snapshot(force=False)` and `Repository.do_timestamp(force=False)` callable as compatibility tombstones, but remove their automatic-publication orchestration. Both must raise the built-in `NotImplementedError` when `force` is omitted, explicitly `False`, or explicitly `True`. Each invocation must leave persisted metadata unchanged and must not call the subclass's `close()` operation. Exception messages are not contractual.

Retirement must not depend on whether publication would previously have been necessary. It applies to unchanged, validly signed metadata, missing or outdated targets references, outdated snapshot references, forced publication, and signatures invalidated by snapshot- or timestamp-key rotation. Neither entry point may automatically publish discovered targets roles, replace references, propagate snapshot information into timestamp metadata, force a new metadata version, or re-sign metadata after key rotation.

The tombstone behavior also supersedes former publication-policy rollback errors: lower targets version information presented to `do_snapshot`, and lower snapshot version information presented to `do_timestamp`, must produce `NotImplementedError`, not the former `ValueError`. Successful publication results and successful no-op tuples are no longer returned.

Remove the retired orchestration rather than retaining an alternative automatic-publication path behind these methods. Do not broaden this retirement into additional capability removals or a redesign of storage, metadata objects, or client verification.

## Features to Preserve
Explicit repository authoring must remain usable independently of either retired method:

- `edit(role)` yields the role's signed payload. Normal completion calls the subclass's `close(role, md)` exactly once and allows explicit changes to persist. Targets created through `TargetFile.from_data` retain their path, length, and hashes.
- The typed editing wrappers remain functional for root, timestamp, snapshot, default targets, and explicitly named delegated targets roles.
- Manual edits may change root settings, timestamp's `snapshot_meta`, snapshot's `meta` entries, and target entries. Explicit metadata references retain their supplied version, length, and hashes without automatic coordination between roles.
- Raising the public `AbortEdit` exception inside an editing block cancels persistence. The context manager handles the exception, execution continues after the block, no `close()` call occurs, and reopening the role does not reveal the attempted changes.
- Readers expose the current explicitly authored payloads and values, including manually maintained snapshot and timestamp references.

Preserve the existing Metadata API, signing, serialization, target descriptions, length/hash verification, fetchers, and configuration. Preserve the secure client lifecycle: bootstrap and root rotation, ordered top-level refresh, metadata caching, target lookup, verified download, missing-target results, per-call target base URL overrides, and operation with and without consistent snapshots. The restored cache lookup must coexist with these features.

Client verification must continue to reject rollback, freeze, tampering, and insufficiently authorized signatures. Preserve delegation traversal, multi-level resolution, delegation ordering, terminating behavior, traversal limits, and rejection of expired delegated metadata. Succinct hash-bin delegation retains its bin namespace, index ordering and naming, deterministic routing, and verification using shared delegated keys. Repository-side publication retirement must not weaken these client checks.

## API Contract
`Updater` remains available from `tuf.ngclient`. Its restored `find_cached_target(targetinfo, filepath=None)` accepts a target descriptor and an optional local filepath, returning the verified local path or `None` as described above. Existing constructor, refresh, target lookup, and download interfaces remain compatible.

`Repository` and `AbortEdit` remain importable from `tuf.repository`. `Repository` remains the storage-extensible metadata-editing base class. Keep the existing subclass boundaries `open(role) -> Metadata`, `close(role, md) -> None`, `targets_infos`, and `snapshot_info`; introduce no new storage interface or concrete storage representation.

Retain these public editing and reading interfaces:

- `edit(role)`: context manager yielding the role's `Signed` payload.
- `edit_root()`, `edit_timestamp()`, and `edit_snapshot()`: context managers yielding `Root`, `Timestamp`, and `Snapshot`, respectively.
- `edit_targets(rolename="targets")`: context manager yielding `Targets` for the default or explicitly named role.
- `root()`, `timestamp()`, and `snapshot()`: return the corresponding current signed payload.
- `targets(rolename="targets")`: returns the current `Targets` payload for the default or explicitly named role.

Both retired publication entry points raise rather than return a result. Callable compatibility does not require particular annotations, internal helper names, or exception text. No additional behavior is prescribed for unsupported `force` argument types.

Ordinary public metadata construction, signing, and serialization remain available for explicit authoring. Preservation does not require writable reader identity, a particular internal storage layout, or copying or pickling metadata objects. No new malformed-payload error contract or additional lookup API is introduced.
