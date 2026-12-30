## Task Description
Update PyAF to restore the forecast-rectifier option deferred from the first round and require explicit structural model choices when reconfiguring transformations, trends, periodic components, or decomposition types.

The public configuration surface is `pyaf.ForecastEngine.cForecastEngine().mOptions`. Restore `mForecastRectifier` with default `None` and supported value `"relu"`. Retire empty structural selections and the three structural reset shortcuts described below, while preserving explicit model selection, autoregression opt-outs, mode presets, and existing forecasting functionality.

## Requirement Changes
Restore forecast rectification through the public training and forecasting APIs. Configure `mForecastRectifier` before training:

- `None` leaves point forecasts unrectified, including negative values.
- `"relu"` replaces negative final, original-scale point forecasts with zero and leaves nonnegative point forecasts unchanged. Rectification must apply after inverse transformation, not merely to transformed-scale predictions.
- Rectification must preserve forecast-frame dimensions and work for single-signal and multi-signal forecasting. A trained engine serialized and restored with dill must retain its configured rectification behavior.
- When prediction intervals are enabled, their future bounds must be finite and contain the resulting point forecasts throughout the requested forecast horizon, including when that horizon exceeds the training horizon. Non-strict containment is sufficient; zero-width intervals remain valid. No particular interval-adjustment formula is required.

The following structural setters must reject an empty list instead of selecting a default component:

- `set_active_transformations(list)`
- `set_active_trends(list)`
- `set_active_periodics(list)`
- `set_active_decomposition_types(list)`

Each rejection must raise the existing `pyaf.TS.Utils.PyAF_Error`, with the exact category-specific `mReason` specified below. The corresponding active mapping must remain equal in value to its state before the call. Mapping object identity is not part of the contract.

`disable_all_transformations()`, `disable_all_trends()`, and `disable_all_periodics()` must remain callable but always reject the operation with their method-specific retirement error. They must not successfully reset the selection, empty the corresponding active mapping, or disappear from the public options surface. Their corresponding mappings must remain unchanged by value.

Explicit baseline choices remain the migration path: select the string model names `None`, `ConstantTrend`, `NoCycle`, and `T+S+R` through their respective setters. These components remain supported. Do not extend the structural retirement to autoregression opt-outs or change mode presets as a consequence of retiring these operations.

## Features to Preserve
Preserve explicit nonempty subset selection across all model categories. A successful setter replaces the previous selection and activates exactly the requested supported names, including multiple competing models rather than only one. Keep the existing known-model catalogs intact, including non-default structural models and all supported decomposition types.

The active attributes remain dictionaries containing every known name in their category, with actual boolean values: selected names map to `True`, and all other known names map to `False`. This applies to `mActiveTransformations`, `mActiveTrends`, `mActivePeriodics`, `mActiveDecompositionTypes`, and `mActiveAutoRegressions`.

In particular, explicit non-default choices such as `Difference`, `LinearTrend`, `BestCycle`, and `TSR` remain usable. Explicit baseline choices replace previous non-default choices. Supported multi-model selections remain usable, including transformations `['None', 'Difference']`, trends `['ConstantTrend', 'LinearTrend']`, periodics `['NoCycle', 'BestCycle']`, and decomposition types `['T+S+R', 'TSR']`.

Unsupported nonempty transformation, trend, periodic, and autoregression selections must continue to raise. This task adds no new exact diagnostic, exception subtype, or post-error-state guarantee for those invalid names.

Preserve both autoregression opt-outs. `set_active_autoregressions([])` and `disable_all_autoregressions()` must succeed and replace the previous autoregression selection with only `NoAR` active, while retaining the complete boolean mapping.

Keep construction and mode switching functional, with these existing settings:

- A newly constructed engine uses fast-mode selections. `enable_fast_mode()` selects transformations `None`, `Difference`, `RelativeDifference`, and `Integration`; trends `ConstantTrend`, `Lag1Trend`, `LinearTrend`, and `PolyTrend`; all known periodics; autoregressions `NoAR`, `AR`, and `ARX`; and only decomposition `T+S+R`. It sets `mQuantiles` to `[20]`, `mCycleLengths` to `[5, 7, 12, 24, 30, 60]`, `mMaxAROrder` to `64`, and `mFilterSeasonals` to `True`, including when restoring fast mode after slow mode. Fast mode does not promise to reset sampling or parallel settings.
- `enable_slow_mode()` activates all known models in every category, sets `mCycleLengths` to `None`, disables seasonal filtering, and disables sampling.
- `enable_low_memory_mode()` restores the fast model selections except that only transformation `None` is active. It sets `mMaxAROrder` to `7`, disables parallel mode, and enables seasonal filtering. It must remain usable for real training and forecasting.

Preserve the existing forecasting boundaries for explicitly configured models: datetime and integer time support, trend and seasonal forecasting, transformation reconstruction, additive and multiplicative decomposition, legacy and Condorcet selection, and `L2` selection. Retain exogenous forecasting with `ARX` and `SVRX`, missing-signal handling with `Interpolate`, `DiscardRow`, and `PreviousValue`, Croston `SBJ` and `SBA` intermittent-demand forecasting, and supported `SVR`, `MLP`, and `XGB` forecasting. Do not introduce stronger numerical guarantees for ill-conditioned relative-difference reconstruction.

Keep prediction intervals with non-strict ordering `lower <= forecast <= upper`; zero-width intervals remain valid. Preserve custom splits, `TSCV`, performance metrics and their aliases, trained-model dictionary/JSON serialization, and dill persistence. Standard and grouped hierarchies retain bottom-up and top-down reconciliation, and temporal hierarchies retain aligned forecasts at their supported resolutions. The autoregression opt-out must remain usable in hierarchical forecasting.

Other existing requirements remain in force except for the explicitly retired structural reset behavior. Restoring the deferred rectifier does not replace or remove any existing forecasting requirement.

## API Contract
All changed configuration methods are available through a fresh `cForecastEngine().mOptions`; no training is required to configure models or observe rejection.

For empty structural lists, raise `pyaf.TS.Utils.PyAF_Error` with these exact `mReason` values:

- `set_active_transformations([])`: `PYAF_ERROR_EXPLICIT_MODEL_SELECTION_REQUIRED 'Transformation'`; preserve `mActiveTransformations`.
- `set_active_trends([])`: `PYAF_ERROR_EXPLICIT_MODEL_SELECTION_REQUIRED 'Trend'`; preserve `mActiveTrends`.
- `set_active_periodics([])`: `PYAF_ERROR_EXPLICIT_MODEL_SELECTION_REQUIRED 'Periodic'`; preserve `mActivePeriodics`.
- `set_active_decomposition_types([])`: `PYAF_ERROR_EXPLICIT_MODEL_SELECTION_REQUIRED 'DecompositionType'`; preserve `mActiveDecompositionTypes`.

For the retired no-argument shortcuts, raise `PyAF_Error` with these exact `mReason` values:

- `disable_all_transformations()`: `PYAF_ERROR_RETIRED_MODEL_RESET 'disable_all_transformations'`; preserve `mActiveTransformations`.
- `disable_all_trends()`: `PYAF_ERROR_RETIRED_MODEL_RESET 'disable_all_trends'`; preserve `mActiveTrends`.
- `disable_all_periodics()`: `PYAF_ERROR_RETIRED_MODEL_RESET 'disable_all_periodics'`; preserve `mActivePeriodics`.

These calls fail rather than returning a successful reset result. Existing successful activation methods retain their existing return behavior. No new exception type is introduced.

`mForecastRectifier` defaults to `None`. When configured as `"relu"` before training, public `forecast(iInputDS, iHorizon)` results must expose rectified original-scale point forecasts in each signal's `<Signal>_Forecast` column. Forecast dimensions and nonnegative point values are unchanged by rectification. Enabled `<Signal>_Forecast_Lower_Bound` and `<Signal>_Forecast_Upper_Bound` columns must provide finite bounds containing the point forecast for every requested future row, including beyond the training horizon. This contract also applies to multi-signal forecasts and trained engines restored through dill.

Unchanged facade APIs retain their existing semantic boundaries: `forecast(iInputDS, iHorizon)` returns a pandas DataFrame containing history and future forecast rows; `to_dict()` returns trained per-signal model information; `to_json()` returns its JSON string representation; and `computePerf(actual, predicted, name)` returns a `cPerf`. Retain public input validation and `PyAF_Error` handling for missing columns, invalid horizons, nonnumeric signals, and invalid exogenous time data. Internal helper identities and unused import aliases are not public requirements.
