## Task Description
Continue the supplied `pypulseq` MRI pulse-sequence toolkit with two changes: implement runtime selection of a process-global hardware-default system, and retire gradient rotation through the top-level public `pypulseq.rotate` API.

Round one retained factory defaults, explicit hardware systems, event construction, rotation, and sequence operations, but deliberately omitted `Opts.set_as_default()` and its implementation. Round two must implement that delayed original functionality. Separately, rotation is being retired so callers construct their intended gradient channels explicitly, using the existing constructors, scaling, and superposition operations.

Work in the existing package. Preserve all other original requirements and public behavior; this is not a rewrite of the toolkit.

## Requirement Changes
Implement the original runtime-default installation feature:

- Calling `system.set_as_default()` on an `Opts` instance makes that instance the process-global `Opts.default`.
- Subsequent construction with `system=None` must use the installed hardware limits and timing settings. This includes gradient amplitude limits and slew-dependent ramp timing, ADC dead time and delay, and RF dead time, delay, and ringdown time.
- Fresh `Opts` instances inherit unspecified fields from the selected default while respecting explicitly supplied fields and the existing unit-conversion rules.
- `Sequence()` without an explicit system must continue to create a fresh `Opts()` rather than use the singleton directly. That fresh system must reflect the currently selected defaults.
- Installing another default changes subsequent construction; it must not rewrite previously constructed systems.
- Explicit `system` arguments remain authoritative. Merely constructing an `Opts` instance must not install it. `Opts.reset_default()` must restore the canonical factory defaults.

Retire the existing top-level rotation entry point while keeping it importable. The following previously supported call patterns must now raise the built-in `NotImplementedError` instead of returning transformed or pass-through events:

- A quarter-turn that transfers an x-gradient to the y channel about z.
- An oblique rotation that splits a gradient into two channel components.
- Rotation of overlapping gradient inputs that previously merged contributions to destination channels.
- A very small rotation whose negligible component was previously discarded.
- A gradient lying along the rotation axis, which previously passed through unchanged.
- A non-gradient event, such as a delay, which previously passed through unchanged.

Axis-aligned gradients and non-gradient events must not remain silent-success exceptions. Do not introduce a replacement rotation API. The delayed default-selection feature and the retired rotation capability are separate requirements; rejecting rotation does not implement default selection.

## Features to Preserve
All original obligations outside the stated rotation retirement remain binding. In particular, preserve:

- Factory initialization, hardware-unit conversion, default-system consumers, explicit-system support, and factory reset.
- Trapezoid construction and its existing fields, including type, channel, amplitude, timing, delay, flat area, and total area. Total area continues to include both half-ramp contributions.
- Explicit gradient scaling, including the original behavior for trapezoidal and arbitrary gradients.
- Same-channel gradient superposition, including channel selection and summed area. No new result representation is required.
- Event alignment. Right alignment must place a shorter event at the end of the block; center alignment must center it within the block duration. Preserve the original alignment functionality without adding identity or mutation guarantees.
- Sequence block insertion and retrieval, timing, serialization round trips, and the remaining original sequence functionality.
- Existing constructor validation. Invalid gradient channels and amplitudes exceeding the applicable system limit still raise `ValueError`; conflicting amplitude-plus-area trapezoid inputs still raise `NotImplementedError`.

Do not replace unrelated constructor validation, scaling, addition, alignment, or sequence operations with rotation-retirement errors. Preserve the existing package exports and original numeric tolerances.

## API Contract
`Opts.set_as_default()` is an instance method that installs its receiver as `Opts.default`. Default-dependent operations must consume the selected system's actual settings, not merely expose the method or update an unused attribute. Existing validation applies under the selected limits. No additional return-value contract is imposed on this method.

`Opts.reset_default()` remains a class method that rebuilds the canonical factory system, including the original hardware limits, raster times, dead times, gyromagnetic ratio, and other default fields. `Opts()` continues to inherit unspecified values from the selected default, and `Sequence(system=None)` continues to obtain a fresh `Opts`. Explicit systems bypass global-default selection as before.

`pypulseq.rotate(*grads, angle, axis)` must remain available from the top-level package. For the six supported call patterns described above, it must raise the built-in `NotImplementedError` and return no event result. No exception-message wording, new exception type, validation order for previously unsupported argument combinations, internal-module import contract, or reflection metadata is prescribed.

The existing signatures and behavior of `make_trapezoid`, `scale_grad`, `add_gradients`, `align`, and the sequence APIs remain unchanged except for their use of the newly installable default system where already applicable.

Keep the original Python 3.8+ target and offline environment constraints. Use the available dependencies; do not install packages or add a custom execution mechanism.
