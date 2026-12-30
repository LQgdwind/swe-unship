## Task Description
Extend the existing C99 units-of-measure library in two ways: implement the array-conversion functionality deferred from the first round, and retire implicit offset stripping in multiplicative algebra on affine units with nonzero additive displacement.

The library represents unit systems, constructs units programmatically, checks convertibility, and creates numeric converters. Displaced affine units represent point quantities: silently discarding their origins during multiplication, division, powers, or roots can conceal modeling mistakes. Callers must explicitly choose an offset-free unit for those operations. Ordinary affine construction and point conversion must remain available.

Keep the existing public headers and library interface. Parsing unit strings and loading XML unit databases remain out of scope.

## Requirement Changes
The former rule allowed affine units in multiplicative algebra by retaining their multiplicative scales and discarding their additive offsets. Replace that behavior only at these boundaries, for valid, non-NULL units and, for binary operations, operands belonging to the same system:

- `ut_multiply`: reject when either operand has nonzero affine displacement. This applies with the affine operand on either side and when both operands are affine.
- `ut_divide`: reject when either the numerator or denominator has nonzero affine displacement.
- `ut_invert`: reject a unit with nonzero affine displacement.
- `ut_raise`: for otherwise valid integer powers other than 0 and 1, reject a unit with nonzero affine displacement. This includes negative powers.
- `ut_root`: for otherwise valid roots greater than 1, reject a unit with nonzero affine displacement, even when its underlying dimensions admit that root.

Each rejection must return `NULL`, with `ut_get_status()` reporting `UT_MEANINGLESS` immediately afterward. Do not return the formerly successful offset-stripped result. Existing argument validation and unrelated error behavior remain unchanged.

These changes do not disable affine-unit constructors or converters, treat zero displacement as nonzero displacement, or retire direct numeric offset converters. Timestamp origins are not the affine displacement targeted by this change.

Array conversion is a separate requirement, not part of the retirement. It was omitted from the first-round task and must now be implemented for both floating-point precisions.

## Features to Preserve
Preserve all original functionality except the affine-algebra behavior explicitly retired above, and restore the deferred array functionality as specified below. In particular:

- **Affine construction and point conversion:** `ut_offset`, including its composition with `ut_scale`, must continue to construct usable units. Converters to and from their underlying units must retain both scale and displacement. Do not satisfy the new rejection rules by disabling these constructors or erasing their offsets.
- **Offset-free algebra:** multiplication, division, inversion, powers, and admissible roots must continue to compose dimensions and multiplicative scales correctly. Full dimensional cancellation remains dimensionless. Units are convertible when their dimensions match; dimensionless base units do not affect convertibility.
- **Neutral affine operations:** raising an affine unit to power 0 must succeed and produce a dimensionless unit convertible to the system's dimensionless one without changing numeric values. Raising it to power 1 and taking its first root must succeed and preserve its full affine conversion, including the displacement.
- **Zero displacement:** a unit constructed with zero offset must remain usable in offset-free algebra, including multiplication.
- **Existing validation:** an inadmissible dimensional root must still fail with `NULL` and `UT_MEANINGLESS`; `ut_scale(0.0, unit)` must still fail with `NULL` and `UT_BAD_ARG`. Preserve other existing argument and unit-system checks.
- **Scalar converters and composition:** keep scalar float and double conversion, the existing converter factories, and composition in first-then-second order. Direct converter arithmetic is not retired by the unit-algebra change.
- **Other unit functionality:** retain unit-system creation and destruction, base and dimensionless units, cloning and freeing, unit inspection, logarithmic units and their existing restrictions, timestamp construction and conversion, and calendar encoding and decoding. Outside the changed affine cases, logarithmic-unit multiplication by a dimensionless unit remains allowed, while existing meaningless logarithmic algebra remains rejected. Timestamp conversions must still account for both scale and origin differences. The exact time-decoding resolution value remains unspecified.

The library must continue to build offline through `setup.sh`. Install `udunits2.h` and `converter.h` to `/usr/local/include`, install the library to `/usr/local/lib`, and run `ldconfig`, so C programs can include both headers on the default include path and link with `-ludunits2`. The only external library needed is the C math library, linked with `-lm`.

## API Contract
Keep the existing public API names, parameter order, and types. The unit-algebra interfaces affected by the retirement are:

- `ut_unit* ut_multiply(const ut_unit* unit1, const ut_unit* unit2);`
- `ut_unit* ut_divide(const ut_unit* numer, const ut_unit* denom);`
- `ut_unit* ut_invert(const ut_unit* unit);`
- `ut_unit* ut_raise(const ut_unit* unit, int power);`
- `ut_unit* ut_root(const ut_unit* unit, int root);`

For the nonzero-affine cases listed under Requirement Changes, these functions return `NULL` and immediately expose `UT_MEANINGLESS` through `ut_get_status()`. Observe that status before another API call or cleanup can change it. Unit-returning functions retain their existing failure/status convention, including the public status values `UT_SUCCESS`, `UT_BAD_ARG`, `UT_NOT_SAME_SYSTEM`, and `UT_MEANINGLESS`.

The preserved construction interfaces include `ut_unit* ut_scale(double factor, const ut_unit* unit)` and `ut_unit* ut_offset(const ut_unit* unit, double offset)`. An affine-unit value plus `offset` equals the equivalent value in the supplied underlying unit; composing with scaling must preserve that meaning. Conversion remains available through `cv_converter* ut_get_converter(ut_unit* const from, ut_unit* const to)`, which returns `NULL` for nonconvertible units.

Implement both deferred bulk-conversion interfaces in `converter.h`:

- `float* cv_convert_floats(const cv_converter* converter, const float* in, size_t n, float* out);`
- `double* cv_convert_doubles(const cv_converter* converter, const double* in, size_t n, double* out);`

Each must apply the supplied converter to every input element and place the converted values in the output buffer, with precision appropriate to the element type. Support both distinct input/output buffers and in-place operation where `in == out`. This applies to identity, scale, offset, Galilean, logarithmic, power, and composite converters created through the public factories. Composite array conversion must apply the first converter and then the second, just like scalar composition. No new partial-overlap, allocation, formatting, or private-call constraints are introduced.

Retain `float cv_convert_float(const cv_converter*, float)`, `double cv_convert_double(const cv_converter*, double)`, and the factories `cv_get_scale(double)`, `cv_get_offset(double)`, `cv_get_galilean(double slope, double intercept)`, `cv_get_log(double base)`, and `cv_get_pow(double base)`, each returning `cv_converter*`. Preserve `cv_converter* cv_combine(cv_converter* first, cv_converter* second)` and converter cleanup through `void cv_free(cv_converter*)`.

Use full double precision where applicable; floating-point results may be compared with a small tolerance. These requirements add no new serialization format, diagnostic wording, pointer-identity guarantee, or restriction on effect-free private computation.
