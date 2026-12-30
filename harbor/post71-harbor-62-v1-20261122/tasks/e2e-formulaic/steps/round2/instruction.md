## Task Description

Retire Formulaic’s built-in `bs(...)` B-spline transform from formula materialization. Natural cubic splines through `cr(...)` remain the supported spline workflow. This is an intentional capability removal, not a numerical correction or an automatic conversion to another basis.

Keep the change focused on B-spline materialization. Preserve supported formula parsing, ordinary model matrices, structured results, categorical encodings, retained transforms, and prediction using captured model specifications.

## Requirement Changes

Built-in `bs(...)` requests through `model_matrix(formula_string, dataframe)` and `Formula(formula_string).get_model_matrix(dataframe)` must raise `ValueError`. The error message must contain both case-sensitive fragments `B-spline` and `retired`; no exact whole-message wording is required.

Retirement applies to automatic and explicit knot selection, the default `bs(x)` form with both `df` and `knots` omitted, explicitly selected degrees, and complete bases requested with `include_intercept=True`. Extrapolation options do not restore support, and `na_action="ignore"` must not bypass retirement. Reject fresh B-spline training materialization rather than creating a reusable B-spline specification.

Reject the entire materialization request when a retired term occurs alongside ordinary numeric terms, on the RHS of a two-sided formula, or within a multipart RHS. Do not substitute `cr`, emit an empty basis, silently omit the term, return only ordinary columns, or return a partial response/design structure.

The rejection boundary is materialization, not parsing. A syntactically valid B-spline `Formula` must remain constructible, including default, explicit-knot, two-sided, and multipart forms. Its subsequent `get_model_matrix(data)` call must raise the retirement error.

## Features to Preserve

Preserve these modeling and prediction behaviors:

- `cr(x, df)` produces the existing natural-cubic cardinal basis with the requested column count, ascending-knot column order, partition of unity, and natural boundary conditions. Retain its nonlinear interpolation between knots; piecewise-linear interpolation is not a substitute.
- `poly` retains ordered raw powers and, by default, orthonormal nonconstant polynomial columns. Captured orthogonalization must reproduce corresponding training rows when reused on training-observation subsets.
- `scale(x)` retains its expression-based column name and centering followed by sample-standard-deviation scaling (`ddof=1`). Prediction uses the training mean and standard deviation, not statistics fitted to prediction data. `center(x)` likewise reuses the training mean.
- Categorical prediction retains training-derived column names, order, and encodings, including zero-filled columns for training levels absent from new data. Unseen levels remain treated as null; under `ignore`, their encoding must agree with that of missing categorical observations, without requiring every encoded value to be NaN. Default missing-category dropping remains synchronized across response and design, and nulls must not become synthetic levels.
- Preserve treatment, sum, and Helmert contrast naming and values, full/reduced-rank handling, `C(...)` categorical wrapping, and explicit level ordering. Helmert contrasts use the unscaled integer convention: contrast `j` assigns `-1` to preceding levels, `+j` to the compared level, and zero to later levels. The ORIGINAL task's polynomial-contrast obligations and the original polynomial-contrast test remain unchanged; this Flip adds no separate polynomial-contrast value-preservation pledge.
- Preserve rank handling for overlapping categorical main effects and interactions. The supported three-factor binary expansion spans the saturated cell space without redundant columns. An isolated full-rank categorical interaction retains one correctly labeled indicator column per Cartesian cell; no additional interaction-column ordering convention is imposed.
- Ordinary multipart formulas retain independent RHS matrices in left-to-right order, each with its own intercept and categorical rank choice. Ordinary two-sided results retain response/design iteration, indexing through a supported positional or named convention, and `.lhs` / `.rhs` access. Neither indexing convention is individually required.
- Numeric missing-data handling retains `drop` as the default, synchronized dropping across response and design, and surviving values in observation order. `raise` produces `ValueError`; `ignore` retains rows, numeric values, and NaN positions. This change does not prescribe pandas index-label retention or resetting.

Retain ordinary formula semantics: one-sided versus two-sided results, automatic unit intercepts and their removal, union and subtraction, interaction-only products, main-effect-plus-interaction expansion, nesting, power expansion and its caret alias, and data-aware dot expansion. Materialized terms remain degree-sorted with stable source order within each degree. Preserve list-based formula construction, content-based equality, structural differentiation, and bare-reference required-variable reporting across both sides.

Keep literal validation: standalone numeric literals other than the intercept literal and string literals are rejected, while numeric scalar interactions remain supported. Preserve `log`, `log10`, `log2`, `exp`, `exp2`, arithmetic through `I(...)`, and lagging with its existing reuse and missing-row behavior. Default `model_matrix` evaluation must still resolve caller-local and caller-global functions.

## API Contract

Keep the public `Formula` and `model_matrix` entry points and the public producers used by the preserved workflows. One-sided formulas return a single matrix; two-sided formulas return the supported response/design structure, and multipart RHS results remain indexable sequences. Default DataFrame-like output must continue exposing standard DataFrame operations, including column and positional indexing, shape, values, conversion, aggregation, and row iteration, without a fixed forwarding allowlist.

Preserve `output="numpy"` array conversion and encoded contents, and `output="sparse"` shape, callable `toarray()` conversion, and encoded contents. This change introduces no additional backing-storage identity requirement. Preserve `cluster_by="numerical_factors"` grouping without changing the column set.

Attached specifications must continue supporting prediction through `get_model_matrix`, and reuse through `model_matrix(existing_spec_or_result, new_data)`, including structured results. `update(output=...)` returns a distinct specification retaining captured transform and encoding state.

Retain attached-specification introspection through `column_names`, `column_indices`, `get_column_indices`, `terms`, and `term_slices`. Column lookup returns indices in requested order. Terms remain one object per formula term in materialized order, not one per encoded column or plain built-in term-name strings; string-subclass term objects are acceptable. Slices select each term’s complete ordered columns and values, including wider categorical terms and correctly positioned following terms. Equivalent Python slice representations are acceptable for both single-column and wider categorical layouts; no particular raw start, stop, or step representation is required.

`subset(...)` must retain parent-derived names, within-term order, contrast rank, and prediction values even when the intercept is excluded. Unknown terms raise `ValueError`. Preserve `get_linear_constraints(...)` string, comma-separated, dictionary, and algebraic workflows, with coefficient columns aligned to specification columns, a two-dimensional coefficient matrix, a one-dimensional values vector, ordered variable names, and dictionary insertion order.

No particular internal layout, helper deletion, import alias, wrapper class, or exception-routing strategy is required. Direct transform imports, custom namespace overrides, and migration of serialized specifications from other versions receive no new contract. Attached-specification preservation adds no separate top-level `ModelSpec` export requirement; existing public API obligations remain unchanged.
