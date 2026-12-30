## Task Description
Complete the second phase of PipelineDP by implementing the original vector-aggregation functionality deferred from round one and retiring the pre-aggregated noise-addition workflow. The supplied implementation provides the scalar framework and supporting APIs; vector aggregation is a delayed original requirement, distinct from the capability being removed.

`DPEngine.add_dp_noise` relies on callers to establish sensitivity outside the engine rather than enforcing contribution bounds itself. Stop offering this convenience operation as a supported anonymization workflow, while retaining its public method as an explicit rejection boundary. Continue supporting aggregation through `DPEngine.aggregate`, including engine-managed contribution bounding and the existing explicitly externally bounded mode.

This change does not retire Gaussian noise generally, change shared noise-calibration formulas, or introduce a replacement API. The environment is offline and dependencies are already installed; do not install packages or access the network.

## Requirement Changes
For valid supported calls, `DPEngine.add_dp_noise(col, params, out_explain_computation_report=None)` must synchronously raise the built-in `NotImplementedError`. Calling the method itself must raise; returning a lazy collection that fails only when evaluated is insufficient.

This retirement covers scalar Laplace and Gaussian requests, both values of `output_noise_stddev`, derived sensitivities, consistent explicitly supplied L1 or L2 sensitivities, and non-unit budget weights. Such calls must no longer return noised values, structured noise-addition results, or calibration information through this method. No exact exception message or additional malformed-input behavior is required. The retirement does not impose a new universal prohibition on effect-free private computation or remove the separate sensitivity and noise-mechanism APIs.

Implement the deferred `Metrics.VECTOR_SUM` subsystem, including its aggregate parameters, `VectorSumCombiner`, vector-noise support, and integration with `DPEngine.aggregate`:

- Accept vector-valued records and expose each partition’s result as `vector_sum`. Sum retained contributions within each privacy-ID/partition group, apply the configured norm bound to that group’s sum, and merge the bounded group contributions before adding noise.
- For `NormKind.Linf`, independently clamp each coordinate to `[-vector_max_norm, vector_max_norm]`; coordinates already in range remain unchanged. For `NormKind.L1` and `NormKind.L2`, rescale the whole vector by the bound divided by its corresponding norm only when that norm exceeds the bound. In-bound and zero vectors remain unchanged.
- Preserve vector dimensionality, reject incompatible input shapes with `TypeError`, and support zero accumulators for empty contributions and empty public partitions. Final results receive coordinate-wise noise through the supported vector-noise mechanisms.
- Support Laplace vector noise with L1 and Linf bounds, and Gaussian vector noise with L2 and Linf bounds. Preserve rejection of unsupported norm/noise combinations rather than silently choosing another mechanism.
- Integrate vector aggregation with the existing computation-report workflow. A vector aggregation’s report must contain a descriptive vector-sum stage and its allocated privacy budget, not an empty or `None` stage. Budget-dependent descriptions resolve after budget computation.

The vector addition must coexist with the retired method: restoring vector support must not restore successful `add_dp_noise` calls.

## Features to Preserve
Keep all existing functionality outside the retired workflow, including scalar aggregations, partition selection, contribution bounding, budget accounting, processing backends, histograms, tuning, and their existing validation boundaries.

In particular:

- Keep `AddDPNoiseParams` importable from `pipeline_dp`, and `DpNoiseAdditionResult` importable from `pipeline_dp.dp_engine`. Valid Laplace and Gaussian parameter objects must remain constructible using their existing fields. Retaining these compatibility names does not require producing results through the retired method.
- Preserve bounded COUNT aggregation across multiple privacy IDs, including the per-user contribution cap and retention of empty public partitions. Preserve per-contribution scalar clipping for SUM.
- Preserve Gaussian COUNT/SUM aggregation with positive delta and rejection of Gaussian aggregation with zero delta. Neither behavior is replaced by the retirement exception.
- Preserve aggregation with `contribution_bounds_already_enforced=True`, including its existing extractor and metric restrictions. Do not expand the retirement to all workflows involving caller preprocessing.
- Preserve the independent `dp_computations.Sensitivities` API: absent L1 and L2 values are derived as `l0 * linf` and `sqrt(l0) * linf`; consistent explicit values are accepted, and contradictory explicit values raise `ValueError`.
- Keep `ExplainComputationReport` available from both `pipeline_dp` and `pipeline_dp.report_generator`. An unpopulated report’s `text()` continues to raise `ValueError`. Reports produced through the output argument and through `DPEngine.explain_computations_report()` must describe the same aggregation consistently, including its method, parameters, partition-selection mode, numbered stages, contribution bounding, and allocated metric budgets. Preserve scalar reporting as well as restoring vector reporting.

Preserve the existing validation that prevents combining VECTOR_SUM with scalar SUM, MEAN, or VARIANCE. Do not otherwise tighten unrelated validation or broaden the deletion scope.

## API Contract
Retain `DPEngine.aggregate(col, params, data_extractors, public_partitions=None, out_explain_computation_report=None)` and its backend collection semantics. Results remain pairs of partition keys and metric results, with named metric attributes such as `count`, `sum`, and the restored `vector_sum`. Continue using the existing budget-accounting lifecycle before evaluating noise-dependent outputs. Public partitions remain represented even when they contain no input; without public partitions, retain the existing private partition-selection behavior.

Restore `AggregateParams` support for `vector_norm_kind`, `vector_max_norm`, and `vector_size`, together with `Metrics.VECTOR_SUM`. `NormKind` remains available through `pipeline_dp.aggregate_params`; its supported vector clipping choices here are `L1`, `L2`, and `Linf`.

Provide the existing vector helper interfaces in `pipeline_dp.dp_computations`: `AdditiveVectorNoiseParams` with fields `eps`, `delta`, `max_norm`, `l0_sensitivity`, `linf_sensitivity`, `norm_kind`, and `noise_kind`, and `add_noise_vector(vec, noise_params)`, returning a NumPy array with one noised value per input coordinate. Preserve these calibration rules, where `d` is the vector dimension:

- Laplace with L1: sensitivity is `max_norm * l0_sensitivity`.
- Laplace with Linf: sensitivity is `max_norm * d * l0_sensitivity`.
- Gaussian with L2: sensitivity is `max_norm * sqrt(l0_sensitivity)`.
- Gaussian with Linf: sensitivity is `max_norm * sqrt(d) * sqrt(l0_sensitivity)`.

Use the allocated epsilon, and delta for Gaussian noise, through the existing scalar mechanism interfaces for coordinate-wise noise. Unsupported combinations raise `ValueError`.

Keep the callable `add_dp_noise` signature unchanged. Its valid supported use with `LocalBackend`, `NaiveBudgetAccountant`, and `AddDPNoiseParams` now has the synchronous rejection contract above. Keep the parameter fields `noise_kind`, `l0_sensitivity`, `linf_sensitivity`, `l1_sensitivity`, `l2_sensitivity`, `output_noise_stddev`, and `budget_weight`, and the compatibility result field names `noised_value` and `noise_stddev`, without re-enabling the removed workflow.
