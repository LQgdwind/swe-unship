## Task Description

Update `mapillary_tools`, the pure-Python library for camera telemetry decoding, GPS interpolation, and image/video sequence processing. Close captures should remain available for downstream frame selection and reconstruction rather than being discarded as duplicates during preprocessing.

This stage has two distinct responsibilities: implement the generic distance sampler deferred from the first stage, and retire proximity-and-heading duplicate rejection from the standalone duplicate-check boundary and the image sequence pipeline. The first-stage implementation intentionally omitted the sampler while retaining the rest of the telemetry, interpolation, and sequence-processing subsystem. Complete that missing functionality without broadening the duplicate-rejection removal or replacing it with another thinning mechanism.

Keep the package installable with `pip install -e .` and importable as `mapillary_tools`. Preserve its deterministic, pure-Python operation without introducing network access or external executable dependencies.

## Requirement Changes

- Implement `mapillary_tools.geo.sample_points_by_distance(samples, min_distance, point_func)` as a generator. It must accept an iterable of samples, including a one-shot iterator. Empty input yields nothing; nonempty input always yields its first sample. For each subsequent sample, use `point_func` to obtain its geographic point and compare its distance against the point associated with the last yielded sample using `gps_distance`. Yield the sample only when that distance is strictly greater than `min_distance`. A skipped sample must not advance the comparison anchor. Yield the original samples in their original order, not their projected points. Heading does not participate in this distance-only decision.
- Retire duplicate classification in `mapillary_tools.process_sequence_properties.duplication_check`. For supported sequences of publicly constructed `ImageMetadata`, return every input image as kept metadata in input order, preserving its explicitly supplied public metadata values, together with an empty error collection. Keep both required threshold keywords accepted, but they no longer determine whether an image is retained. This applies to coincident or nearby captures, absent headings, headings crossing north, circularly equivalent headings, and chains previously affected by last-kept comparison anchoring.
- Remove duplicate rejection from the image branch of `process_sequence_properties`. Continue accepting `duplicate_distance` and `duplicate_angle`, including through ordinary calls that omit optional arguments, but do not use them to discard images or convert them into duplication errors. Otherwise valid close captures must proceed through normal grouping and sequence assignment.

Retaining a former duplicate candidate does not guarantee its survival: it remains subject to every other applicable validation. In particular, retaining an intermediate detour must expose the resulting sequence to the existing capture-speed calculation. If the sequence exceeds the speed limit, every image in it must receive the existing capture-speed error rather than allowing duplicate removal to hide the detour.

Distance sampling is an explicitly requested operation for direct callers. Do not use the newly implemented sampler to restore duplicate rejection or equivalent thinning inside either changed image-processing boundary.

## Features to Preserve

Preserve the rest of the original library and its documented behavior, including data models, telemetry decoding and subtype interpolation, MP4 parsing/building, CAMM track construction and round-tripping, geographic interpolation, EXIF/upload helpers, and unaffected video processing. The removal concerns only image duplicate classification and its pipeline rejection policy.

In particular:

- Keep `MapillaryDuplicationError` and `MapillaryDescriptionError` importable, with their existing documented attributes and `MapillaryDuplicationError` remaining a subclass of `MapillaryDescriptionError`. Removing a producer does not remove its public exception type.
- Preserve `geo.Point`, `gps_distance`, bearing calculations, and `diff_bearing`. The latter still returns the smallest circular angular difference in `[0, 180]`, including across north and for opposite headings.
- Preserve `interpolate_directions_if_none`: retain supplied headings, fill missing headings using the bearing to the next point, and preserve its existing final-point and singleton handling. The sampler addition must not replace or disable this independent functionality.
- Continue rejecting null-island image coordinates with `ErrorMetadata` carrying `MapillaryNullIslandError`, without rejecting otherwise valid neighboring images merely because they share a folder.
- Preserve whole-sequence excessive-speed rejection with `MapillaryCaptureSpeedTooFastError`, including validation before distance-based sequence splitting. Keep the remaining split, zigzag, and validation behavior intact.
- Preserve image grouping by folder, camera make/model, dimensions, and `MAPCameraUUID`. An absent camera UUID remains distinct from explicitly supplied camera UUIDs. Each final valid sequence receives a non-`None` `MAPSequenceUUID`; images in the same sequence share it, and distinct sequences receive distinct identifiers. No particular identifier spelling is required.

Standalone cases already retained by `duplication_check`—including empty input, singletons, sufficiently separated images, and heading mismatches—must continue to work. Its input-order requirement does not impose a new input-order requirement on the pipeline, which retains its existing grouping and sorting behavior.

## API Contract

Maintain these calling boundaries:

- `mapillary_tools.geo.sample_points_by_distance(samples, min_distance, point_func) -> generator`: project samples only to obtain the points used for `gps_distance`; emit original samples according to the strict, last-yielded distance rule above. Colocated subsequent samples are not yielded at a zero threshold.
- `mapillary_tools.process_sequence_properties.duplication_check(sequence, *, max_duplicate_distance, max_duplicate_angle)`: retain the callable and both required keyword arguments. Return a pair containing all supported input images in input order and an empty error collection. Empty input produces two empty collections. Do not produce `MapillaryDuplicationError` results from duplicate classification.
- `mapillary_tools.process_sequence_properties.process_sequence_properties(metadatas, cutoff_distance=100, cutoff_time=60, interpolate_directions=False, duplicate_distance=0.1, duplicate_angle=5, max_capture_speed_kmh=400, skip_zigzag_check=False)`: preserve the entry point, optional arguments, and normal omitted-option invocation. Duplicate-related arguments remain compatibility inputs, not rejection controls. Return normal metadata or existing validation errors as appropriate; otherwise valid close captures remain images and receive normal sequence identifiers.

These call shapes describe supported usage, not additional reflection or annotation requirements. Keep existing metadata construction and unrelated public APIs compatible.
