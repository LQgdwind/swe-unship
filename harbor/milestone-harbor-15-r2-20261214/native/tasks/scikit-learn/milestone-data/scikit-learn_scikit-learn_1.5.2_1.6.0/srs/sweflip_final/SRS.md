## Task Description

Concentrate `sklearn.preprocessing.LabelEncoder` on NumPy-based target processing while adding explicit handling of unseen evaluation labels against a fixed training vocabulary. Retire its non-NumPy Array API dispatch capability without changing shared Array API infrastructure or neighboring label-preprocessing APIs.

Extend `transform` with a keyword-only `unknown_value` option. The default remains strict: unseen labels are errors. An explicitly supplied valid negative integer instead encodes unseen labels with that sentinel, leaving fitted classes and known-label codes unchanged.

Update the affected API docstrings and `doc/modules/preprocessing_targets.rst` to explain the supported input boundary, sentinel encoding, validation rules, and strict inverse decoding.

## Requirement Changes

With `array_api_dispatch=True`, `LabelEncoder.fit`, `fit_transform`, `transform`, and `inverse_transform` must reject inputs whose resolved namespace is non-NumPy. Raise `TypeError` containing `LabelEncoder does not support non-NumPy Array API inputs`. This applies to nonempty and empty inputs, even when the input also offers NumPy conversion. Rejection must occur before implicit NumPy conversion, fitted-state validation, or empty-input handling. Supplying `unknown_value` must not bypass this boundary.

Both existing capability interfaces must report `array_api_support=False`: `__sklearn_tags__().array_api_support` and `_more_tags()['array_api_support']`. Retain the structured tag interface and its existing target-label metadata.

Keep this retirement local to the LabelEncoder boundary in `sklearn/preprocessing/_label.py`; do not remove or revert shared encoding or namespace functionality. NumPy inputs remain supported by all four methods with dispatch enabled. With dispatch disabled, ordinary Python sequences and existing NumPy-convertible inputs remain supported; the change must not become unconditional rejection of convertible objects.

Preserve the following adjacent behavior:

- Numeric and string NumPy arrays and Python sequences retain sorted unique `classes_`, stable codes for duplicate labels, and equivalent fitting through `fit` and `fit_transform`. Negative numeric training labels remain valid labels. `fit` returns the estimator itself.
- Existing `transform(y)` calls retain known-label codes, current casting behavior, unseen-label `ValueError`, and unfitted `NotFittedError`. Retain existing one-dimensional input validation, including rejection of scalar string input.
- Ordinary empty NumPy transformation returns a one-dimensional empty integer array. Empty inverse transformation returns a one-dimensional empty array with the fitted labels’ dtype.
- Valid reordered and repeated inverse indices decode to their corresponding fitted labels. Negative and out-of-range indices remain errors.
- Existing supported missing-label handling remains intact, including ordinary transformation of fitted missing labels. Label encoders continue to accept `y` as a keyword for `fit_transform` and do not acquire `set_output`.

Do not change `LabelBinarizer`, `label_binarize`, or `MultiLabelBinarizer` semantics. Retain their existing one-vs-all and collection-of-labels representations, class ordering, dense and sparse output behavior, inverse decoding, and input-validation boundaries. Existing handling of nullable pandas targets, unknown labels, explicit class order, repeated labels, and empty multilabel samples remains separate from this addition. Unrelated APIs remain outside the change’s scope.

## New Requirements

Add `LabelEncoder.transform(y, *, unknown_value=None)`.

When `unknown_value` is `None`, including when explicitly supplied, retain the ordinary strict transformation behavior for numeric and string vocabularies. A valid sentinel is a Python or NumPy integral scalar satisfying `np.iinfo(np.intp).min <= unknown_value < 0`, excluding Python and NumPy booleans. The platform-derived lower bound is inclusive.

In sentinel mode:

- Return a NumPy array of shape `(n_samples,)` with dtype `np.intp`. Known labels keep their fitted codes; every unseen label receives the exact supplied sentinel. Support known-only, mixed, all-unknown, and empty numeric and string batches, including repeated unknown labels.
- Empty input returns shape `(0,)` with dtype `np.intp`, after sentinel validation.
- Do not extend or mutate `classes_`, mutate input labels, or alter their contents or dtype. This includes unsuccessful calls rejected for an invalid sentinel.
- Preserve complete string identity. Unknown strings must not become known through truncation to the fitted vocabulary’s string width. Sentinel lookup must not introduce numeric-string coercion; ordinary default-mode casting remains unchanged.
- Respect fitted missing-label semantics. Numeric NaN keeps its fitted code when present in the vocabulary and receives the sentinel when unseen. Supported object vocabularies containing strings, `None`, and NaN retain their existing class ordering and known-label codes; an unseen NaN receives the sentinel even when `None` is known.

Reject booleans, non-integral values, nonnegative integers, and integers below the actual `np.intp` lower bound with `ValueError`. Validation must be independent of batch contents and precede supported NumPy conversion, empty handling, and encoding. Do not clip, wrap, truncate, substitute another value, return object output, or expose assignment-time overflow instead of this validation error.

Document `unknown_value` under `transform`’s Parameters, including its default, accepted interval, boolean exclusion, output dtype, and batch-independent validation. Explain that sentinel codes cannot be inverse-decoded. Include executable NumPy examples of mixed known/unknown encoding and explicitly handled strict-default and inverse rejection. Provide examples in both the transform docstring and the Label encoding documentation section; docstring examples must supply their own imports and execute without injected globals.

## API Contract

The public methods are `fit(y)`, `fit_transform(y)`, `transform(y, *, unknown_value=None)`, and `inverse_transform(y)`. Passing the sentinel positionally to `transform` raises `TypeError`.

For transformation, preserve this error precedence: non-NumPy namespace rejection under enabled dispatch first, then unfitted `NotFittedError`, then `unknown_value` validation. Consequently, an invalid sentinel does not override namespace rejection or unfitted-state rejection, including for empty batches. Inverse transformation likewise rejects non-NumPy dispatch inputs before fitted-state checking, regardless of batch size.

For fitted encoders with otherwise supported input, invalid sentinel options raise `ValueError` before any input conversion. Valid sentinel mode returns exact `np.intp` codes without vocabulary or input mutation. Omitted or explicit `None` retains unseen-label `ValueError` rather than enabling fallback encoding.

`inverse_transform` remains strict: negative sentinel codes produced by the new option raise `ValueError`, as do other negative or out-of-range indices. No placeholder class, inverse sentinel option, or automatic vocabulary expansion is introduced.
