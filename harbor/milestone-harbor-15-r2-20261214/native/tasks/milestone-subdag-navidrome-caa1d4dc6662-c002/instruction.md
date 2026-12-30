## Task Description

Update Navidrome’s missing-track scanner to prevent similar intrinsic metadata in separate libraries from triggering automatic track identity and annotation transfers. Retire automatic property-based cross-library reconciliation while retaining MusicBrainz-backed automatic matching. Add an explicit read-only candidate preview so possible relocations can be inspected without reconciling tracks.

The existing entry point is `processCrossLibraryMoves` in `scanner/phase_2_missing_tracks.go`. Preserve its signature and both recent-file repository lookup interfaces. No new REST endpoint or persistent configuration switch is required.

## Requirement Changes

Ordinary automatic cross-library processing must never call `FindRecentFilesByProperties`. A missing track without `MbzReleaseTrackID` remains unresolved by this handler. A MusicBrainz lookup that errors, returns no candidates, or returns no acceptable candidate must not initiate property fallback. Unresolved tracks cause no move-related mutation transactions, media-file updates, replacement-row deletions, annotation reassignments, or `totalMatched` increments, and do not independently set `state.changesDetected`. This restriction does not disable separately configured finalization purging.

Preserve these adjacent scanner contracts:

- Within-library reconciliation through `processMissingTracks` retains exact-match precedence, equivalent matching outside the single-pair shortcut, and the existing one-missing/one-matched PID shortcut, including when that pair’s metadata does not match. Successful moves preserve the missing track’s ID and adopt destination data. A group with a successful local match returns nil for downstream processing; an unmatched group passes through. Preserve existing local move-error propagation.
- Automatic MusicBrainz-backed matching uses `FindRecentFilesByMBZTrackID` with the complete missing track and its `CreatedAt` cutoff. Select an exact candidate in preference to other candidates. A sole non-exact candidate is accepted only when `IsEquivalent` succeeds; multiple candidates without an exact match are not selected. There is no unconditional cross-library single-candidate shortcut. Preserve the existing repository-level exclusion of same-library search results.
- A MusicBrainz lookup error for one track does not prevent reconciliation of a subsequent track. Retain ordinary cross-library continuation after per-track move failures.
- Accepted MusicBrainz moves write destination data under the missing track’s ID, delete the selected replacement row, increment `totalMatched`, and set `state.changesDetected` to true. Preserve existing transactional move and media-file error handling. When album IDs differ, reassign annotations from the old album to the destination album, deduplicating reassignment by target album across moves. Unchanged album IDs require no reassignment. An annotation reassignment error does not prevent successful track reconciliation.
- The producer continues forwarding missing PID groups even without local candidates. Do not restrict downstream processing to groups that already contain local matches.

Finalization remains independently callable. Return an incoming non-nil error unchanged without purging. `PurgeMissingAlways` purges on quick and full scans; `PurgeMissingFull` purges only on full scans; `PurgeMissingNever` does not purge. Reported deletions set `changesDetected` to true; zero deletions leave an initially false flag false. Preserve existing purge-error propagation.

## New Requirements

Provide read-only candidate preview through the existing cross-library handler. Preview discovers possibilities rather than deciding whether a track moved, and supports both intrinsic-property discovery and MusicBrainz discovery.

Process input missing tracks in order and invoke the report callback once per track. Its first argument is the complete input track, preserving its ID, source `LibraryID`, and other data. For a nonempty `MbzReleaseTrackID`, use `FindRecentFilesByMBZTrackID` and basis `musicbrainz`; otherwise use `FindRecentFilesByProperties` and basis `properties`. Pass the input track and the explicit preview cutoff to the selected lookup instead of using `CreatedAt`. Do not fall back between lookup types.

For each successful lookup, exclude candidates whose `LibraryID` equals the input track’s `LibraryID`. Sort the remaining candidates by ascending `LibraryID`, then ascending media-file `ID`. Report all remaining candidates, including ambiguous and non-equivalent candidates, without selecting a winner or applying `Equals` or `IsEquivalent` as acceptance filters. Successful reports have empty error text, including when no candidates remain.

If either lookup fails, report its `err.Error()` text and no candidates for that track, discarding any candidates returned alongside the error. Continue reporting subsequent tracks.

Preview performs only the selected recent-file lookups and report callbacks at the datastore boundary. It must not open mutation transactions, write or delete media files, reassign album annotations, or purge missing files. Leave `totalMatched` and `state.changesDetected` unchanged regardless of their initial values or whether a candidate would qualify for automatic reconciliation.

## API Contract

Retain `processCrossLibraryMoves(in *missingTracks) (*missingTracks, error)`. Preview activates only when `p.ctx` contains both values below under string keys:

- `navidrome.scanner.crossLibraryMovePreview`: a non-nil callback of the exact type `func(model.MediaFile, string, model.MediaFiles, string)`. Its arguments are the complete input missing track, matching basis, candidate files, and lookup-error text.
- `navidrome.scanner.crossLibraryMovePreviewSince`: a `time.Time` cutoff.

Missing keys, incorrectly typed values, incomplete context values, and typed-nil callbacks leave ordinary automatic processing active, subject to the prohibition on automatic property queries. An invalid preview context must not invoke its callback or replace the ordinary `CreatedAt` cutoff.

After preview reporting, return the original input group and nil error. Per-track lookup failures are callback reports, not handler return errors. Ordinary cross-library processing also retains its original-group return behavior and nil handler error after per-track processing. Nil input returns nil and nil error in either mode, without repository activity or callbacks. Nil and empty candidate slices are equivalent representations of no candidates.

Retain the existing repository lookup interfaces `FindRecentFilesByMBZTrackID(model.MediaFile, time.Time) (model.MediaFiles, error)` and `FindRecentFilesByProperties(model.MediaFile, time.Time) (model.MediaFiles, error)`. The context/callback protocol is the required preview interface; an exported `PreviewCrossLibraryMoves` function or `CrossLibraryMovePreview` report type is not required.
