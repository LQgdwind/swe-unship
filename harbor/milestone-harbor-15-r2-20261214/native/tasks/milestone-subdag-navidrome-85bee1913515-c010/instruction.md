## Task Description

Change missing-track reconciliation so that recovering a moved or renamed track does not transfer album stars or ratings. Recognizing a relocation establishes track identity, not ownership of another album’s annotations. Keep automatic track recovery within and across libraries while leaving album annotations attached to their existing albums.

Add a read-only inspection method on `model.MediaFile` that describes a prospective move’s surviving identity, discarded identity, destination, and album-annotation policy. Maintenance tools must be able to obtain this report without performing reconciliation or accessing persistence.

## Requirement Changes

Retire automatic album-annotation reassignment from scanner relocation recovery in `scanner/phase_2_missing_tracks.go`. Neither `phaseMissingTracks.moveMatched` nor its reconciliation callers may invoke `AlbumRepository.ReassignAnnotation`. This applies within and across libraries, whether album IDs change or remain equal. Album stars and ratings must not migrate as a side effect of recognizing a moved track.

This removal must not disable reconciliation. A successful move continues to retain the missing source track’s ID, adopt the matched destination’s location and metadata, including its library and album IDs, and delete the destination’s discarded row. Preserve existing identity-based track annotations and references. Successful scanner matching continues to increment `totalMatched` and set `changesDetected`. An unavailable or rejecting album-reassignment operation must not prevent an otherwise successful move, because reconciliation no longer calls it.

Keep `AlbumRepository.ReassignAnnotation` available with its existing API and persistence behavior for other callers. Do not remove or neutralize the repository operation. Phase-specific annotation-deduplication fields and synchronization are not retained interfaces.

Preserve the adjacent scanner boundaries:

- Within-library matching prioritizes exact matches. A group with a sole missing track and sole matched track sharing a persistent identity still supports relocation when the tracks are neither exact nor equivalent. Equivalent matching remains supported when no better match is available, including among multiple candidates. Multiple candidates providing neither an exact nor an equivalent match must not cause a move.
- Cross-library recovery retains its existing MusicBrainz release-track matching priority, intrinsic-property fallback, exact and equivalent matching boundaries, same-library exclusion, and ambiguity handling. Do not replace automatic cross-library reconciliation with preview-only behavior.
- Missing-group production retains each nonempty persistent-identity group containing missing tracks, including groups without local matches. Preserve each group’s PID and separate missing and matched contents. Emitting a group with matches must not suppress a different missing-only group. Groups without missing tracks are not emitted.
- Existing multi-library scanner behavior remains unchanged, including library assignment, isolation, scan state, statistics, scan properties, warning/error handling, and recovery. Preserve these existing boundaries rather than broadening or redesigning multi-library scanning.

## New Requirements

Add `func (mf MediaFile) PreviewMoveTo(target MediaFile) map[string]string` in package `model`. The method must be available on a `MediaFile` value, not only on a pointer. The receiver represents the source identity that would survive reconciliation; `target` represents the prospective destination whose separate row would be discarded.

Return a complete report with exactly these entries and no additional keys:

- `trackId`: the receiver’s `ID`.
- `discardedTrackId`: `target.ID`.
- `fromLibraryId`: the receiver’s `LibraryID` represented as a decimal string.
- `toLibraryId`: `target.LibraryID` represented as a decimal string.
- `fromAlbumId`: the receiver’s `AlbumID`.
- `toAlbumId`: `target.AlbumID`.
- `destinationPath`: `target.Path`.
- `albumAnnotationPolicy`: the fixed string `retain-existing`.

The report must describe both changed and unchanged library or album boundaries. Return every key for zero-value media files: empty string fields remain empty, and zero library IDs are represented as `0`. Signed library IDs retain their sign in decimal form. Report the supplied destination path literally, without normalization or validation.

Previewing must not mutate either input, including reference-valued data such as tags. It must not perform repository operations, look up records, validate whether a relocation is permissible, or execute a move. The method returns no error. It describes supplied values and does not establish that a valid scanner match exists.

## API Contract

Keep the existing datastore transaction interface and within-library and cross-library reconciliation entry points intact. `MediaFileRepository.FindRecentFilesByMBZTrackID` and `FindRecentFilesByProperties` retain their existing repository matching semantics; this task does not expand those interfaces or their candidate-selection boundary. Within-library processing returns no downstream group after successful matching and passes unmatched groups onward. Cross-library processing accepts nil input without work; otherwise it retains its existing group return behavior.

Cross-library search and relocation failures remain gracefully handled per file without falsely recording a successful match. Within-library movement failures continue to propagate. Track update and discarded-row deletion remain transactional. Preserve wrapped movement errors identifying `update matched track` and `delete discarded track`, rather than suppressing persistence failures as part of the annotation-policy change. No particular internal locking arrangement or transaction scheduling is part of the new preview contract.

Finalization returns an earlier error unchanged and does not purge missing files in that case. With no earlier error, `PurgeMissingAlways` removes missing rows during quick and full scans; `PurgeMissingFull` removes them only during full scans; and `PurgeMissingNever` leaves them during both scan types. Purging leaves present rows intact. Actual deletion sets `changesDetected` to true; skipped cleanup must not itself mark a change. Preserve purge-error propagation, including the `error deleting missing files` context. Successful finalization returns nil.

The preview API returns only the specified string map. It introduces no persistence dependency, validation result, or automatic reconciliation trigger. Existing album-repository functionality, other model APIs, and unrelated scanner cleanup remain outside the annotation-transfer removal.
