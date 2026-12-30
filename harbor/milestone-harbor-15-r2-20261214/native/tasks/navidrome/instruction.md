## Task Description

Replace automatic cross-library track reconciliation with read-only administrator review. Separate libraries must remain explicit track-identity boundaries: scanning must not silently merge track identities or transfer album annotations between collections. Administrators should instead be able to inspect potential relocation destinations and their comparison evidence without applying a move.

Limit the change to retiring the scanner’s cross-library processing and adding the review endpoint. Preserve within-library reconciliation, missing-file purge policy, existing repository discovery semantics, and library-management behavior. This task does not add an operation to approve or apply a relocation.

## Requirement Changes

In `scanner/phase_2_missing_tracks.go`, retain `phaseMissingTracks.processCrossLibraryMoves(in *missingTracks) (*missingTracks, error)` as a successful no-op:

- Nil input returns nil and nil error without work.
- Non-nil input returns the identical input pointer and nil error, preserving the complete group: library information, PID, missing and matched collections, and nested model data.
- Perform no discovery, transaction, media-file save or deletion, or album-annotation reassignment. Stored source and destination rows remain unchanged.
- Leave `totalMatched`, `changesDetected`, and processed-annotation state unchanged, including preexisting nonzero counters and true state.

This boundary also applies when the production scanning pipeline receives an otherwise reconcilable cross-library group. It does not prohibit legitimate within-library reconciliation or configured finalization purges.

Preserve the adjacent scanner behavior:

- Within-library reconciliation retains exact matching, existing equivalent matching, the single-missing/single-matched PID fallback, exact-match priority, rejection when multiple candidates contain neither an exact nor equivalent match, and move-error propagation. Successful moves retain the missing identity with destination data, delete the discarded destination row, update reconciliation state, and consume the group. An unmatched group passes through unchanged.
- Shared move handling still transfers album annotations when AlbumID changes and suppresses transfer when it does not. Retain duplicate-transfer suppression and graceful handling of annotation-reassignment errors.
- Missing-track production continues to emit complete nonempty-PID groups containing missing files even without local matches. Preserve library scoping, exclusion of groups without missing files, and unchanged reconciliation state during production.
- Finalization returns a prior error by identity without purging. `PurgeMissingAlways` purges on quick and full scans; `PurgeMissingFull` purges only on full scans; `PurgeMissingNever` purges on neither. Successful deletion of rows sets `changesDetected` true; deleting zero rows leaves initially false state false. Retain existing purge-error behavior.

Keep `FindRecentFilesByMBZTrackID` and `FindRecentFilesByProperties` available with their existing repository semantics. Retire the automatic scanner consumer, not those APIs or their matching boundaries.

## New Requirements

Add authenticated, administrator-only `GET /api/library/{id}/relocation-candidates?missingId={mediaFileID}&since={RFC3339Nano}` beneath the existing native library resource router.

Authenticated non-admin callers receive HTTP 403 before domain repository acquisition, library/source reads, or discovery. For administrators, validate all parameters before accessing domain repositories: `id` must parse as a positive integer, `missingId` must be nonempty, and `since` must be explicitly supplied and parse as RFC3339Nano. There is no default timestamp. Invalid parameters return HTTP 400.

Load the requested library exactly once using the parsed ID. After successful library loading, load the source exactly once using `missingId`. A lookup returning `model.ErrNotFound` produces HTTP 404; an unexpected loading error produces HTTP 500. Return HTTP 409 if the loaded source is not missing or belongs to another library. Each failure stops all subsequent lookup and discovery operations.

Use the existing discovery APIs to expose evidence rather than choose a winning destination:

- If the source has a nonempty `MbzReleaseTrackID`, query `FindRecentFilesByMBZTrackID` first and exclude results belonging to the source library.
- If no eligible MusicBrainz results remain, query `FindRecentFilesByProperties`. Sources without that identifier use properties directly. Exclude same-library results from properties as well.
- If eligible MusicBrainz results remain, do not query properties or combine tiers.
- Either discovery error returns HTTP 500, including an error during property fallback. A MusicBrainz error must not fall through to properties.
- Pass the loaded source and parsed `since` instant unchanged to discovery. Return every eligible result from the selected tier, including candidates satisfying neither comparison predicate. Do not require an exact match or a sole equivalent candidate.

Every success and error path must be domain-read-only. Do not mutate source or candidate model data, save or delete media files, reassign album annotations, mutate libraries, request scans, operate watchers, or emit domain refresh broadcasts. Existing enclosing authentication and last-access bookkeeping remains unchanged and is outside this guarantee.

## API Contract

Successful review returns HTTP 200 with `Content-Type: application/json`. The response contains these top-level fields:

- `source`: an object containing exactly `id`, `libraryId`, `path`, and `albumId` from the loaded source.
- `since`: the parsed timestamp formatted as RFC3339Nano, preserving its offset and fractional seconds as represented by that format.
- `candidates`: an array of objects containing exactly `id`, `libraryId`, `path`, `albumId`, `tier`, `exact`, and `equivalent`.

`tier` is `musicbrainz` or `properties`, according to the selected tier. Compute `exact` directly using `source.Equals(candidate)` and `equivalent` using `source.IsEquivalent(candidate)` without redefining their semantics. Sort ascending by numeric library ID, then media-file ID, then path. Preserve every eligible result rather than deduplicating by identity. Empty discovery is successful and encodes `candidates` as `[]`, not null. No new exact error-body wording or serialization-error response contract is required.

Keep `nativeapi.New(ds, share, playlists, insights, libraryService) *Router`, the existing `core.Library` interface, and its constructor callable without adding review requirements to the service interface. Preserve library CRUD and user-library GET/PUT delegation without route shadowing, including administrator authorization and existing validation. Malformed association JSON and invalid assignments remain HTTP 400 failures without persistence. Regular users still require at least one library. Successful association updates persist, broadcast their existing refresh event, and return updated associations without starting scans or watchers.

Retain existing library lifecycle effects: successful creation starts watching and requests a scan; path changes restart watching and request a scan; deletion stops watching and requests a scan. Name-only updates do not restart watchers or trigger scans. Preserve successful refresh broadcasts and suppression of successful-operation lifecycle effects after failed persistence. The review route must not replace or alter these management operations.
