## Task Description

Retire automatic timestamp interpretation from `rko_lio::core::process_timestamps`. Sensor integrations must explicitly declare both the raw timestamp units and whether timestamps are absolute or relative to the scan header. Inferring this metadata from scan duration or endpoint proximity can silently assign the wrong units or clock origin.

Keep the existing timestamp-processing API and its explicit conversion functionality. This is a focused removal of automatic interpretation, not a replacement of the timestamp subsystem or a change to the surrounding LiDAR-inertial odometry algorithms. The relevant public declaration is in `rko_lio/core/process_timestamps.hpp`, with the current implementation in `rko_lio/core/process_timestamps.cpp`.

## Requirement Changes

For nonempty input, require declared units and an explicitly selected time basis:

- If `multiplier_to_seconds` is `0`, throw `std::runtime_error`. Do not infer seconds or nanoseconds from the raw timestamp spread. Supplying `force_absolute`, `force_relative`, or both does not waive the unit requirement.
- If both `force_absolute` and `force_relative` are `false`, throw `std::runtime_error`, including when a multiplier is explicitly supplied. Neither endpoint's proximity to the header or to zero may select a time basis.
- Keep the configuration defaults unchanged: `multiplier_to_seconds = 0`, `force_absolute = false`, and `force_relative = false`. Consequently, a default-constructed configuration is rejected for nonempty input. Do not silently replace the defaults with an assumed unit or basis.

Empty-input validation takes precedence over missing metadata. An empty `raw_timestamps` vector must continue to throw `std::invalid_argument`, whether the configuration is missing metadata or supplies valid explicit absolute metadata. It must not instead produce the new missing-metadata error or attempt to calculate extrema.

Remove obsolete descriptions of automatic interpretation from the public API documentation so that callers are told to provide sensor metadata explicitly. No particular exception message or diagnostic output is required.

## Features to Preserve

Preserve explicit timestamp conversion and processing for finite supported inputs. `multiplier_to_seconds` maps raw units to seconds, and results remain expressed in nanoseconds. Retain explicit seconds (`1`), nanoseconds (`1e-9`), and custom microsecond units (`1e-6`); removing inference must not narrow conversion to seconds alone.

With declared units, `force_absolute` leaves converted timestamps unshifted, even when their values look like relative offsets. Otherwise, `force_relative` adds `header_stamp` to every converted timestamp and to both extrema. Explicit relative processing remains available for inputs that would not have matched the former heuristics. When both force flags are true and units are declared, absolute processing wins: return the unshifted converted result rather than rejecting conflicting flags or adding the header.

Keep the adjacent core APIs and their existing semantic boundaries unchanged:

- `IntervalStats` continues accumulating sample counts, angular-velocity and acceleration sums, acceleration-magnitude mean, and squared-deviation statistics. Reset clears every field, and constant acceleration magnitude retains zero variance.
- `voxel_down_sample` retains empty-input handling and one output per occupied voxel. Separated occupied voxels remain distinct, coarser voxels can merge them, and input reordering does not change the occupied-voxel set; representative choice and output order need not be stable.
- `preprocess_scan` retains range clipping and its existing single- and double-downsampling behavior. Single downsampling leaves `map_frame` empty; double downsampling produces the existing finer map cloud and coarser keypoints without changing the retained filtered cloud.
- `LIO` continues dropping IMU measurements before the first LiDAR scan, compensating gravity, subtracting gyro bias, integrating rotation and translational motion, and maintaining interval statistics. Preserve identity-extrinsic equivalence and rotation of angular velocity into the base frame without imposing a new first-sample policy on nonidentity extrinsics.
- Scan registration retains first-scan map initialization at scan-end time, pose-history entries, stationary alignment, translation and rotation recovery, and operation with deskew disabled. Registration continues re-anchoring the IMU pose and time to the optimized LiDAR state, and empty registration timestamps continue throwing `std::invalid_argument`.

These are preservation boundaries for the existing APIs, not requests to redesign or broaden them.

## API Contract

Keep namespace `rko_lio::core` and the public function signature `Timestamps process_timestamps(const std::vector<double>& raw_timestamps, Nsec header_stamp, const TimestampProcessingConfig& config);` unchanged.

Retain `Nsec` as `std::chrono::nanoseconds` and `TimestampVector` as `std::vector<Nsec>`. `Timestamps` retains the fields `Nsec min`, `Nsec max`, and `TimestampVector times`. `TimestampProcessingConfig` retains the fields `double multiplier_to_seconds`, `bool force_absolute`, and `bool force_relative`, with the defaults specified above.

Successful calls return the complete converted timestamp vector in input order, with matching minimum and maximum values after the selected basis treatment. Do not sort, omit, or collapse point timestamps. Explicit conversion retains the existing nanosecond results; this change introduces no additional general rounding guarantee.

The error contract is `std::invalid_argument` for empty input and `std::runtime_error` for nonempty input lacking units or a time basis. Both validation requirements apply independently: a selected basis cannot compensate for undeclared units, and declared units cannot compensate for an unselected basis.

This task introduces no behavior guarantees for negative, nonfinite, or effectively-zero nonzero multipliers, nonfinite raw timestamp values, or arithmetic overflow.
