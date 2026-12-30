## Task Description

Restore the automatic polymorphic class-hook dispatch deferred from round one, and retire explicit named export views from `Model.to_primitive` while retaining ordinary primitive serialization and the existing native serialization boundary.

Primitive serialization should not double as a presentation-projection interface that applications might mistake for an authorization boundary. Applications needing presentation-specific projections must perform that projection outside this entry point.

The retirement is limited to rejecting explicitly supplied nonempty string roles at the public primitive serialization call. Keep role declarations, model construction, validation, role factories, and the retained native-role workflows available. The relevant interfaces are defined in `schematics/models.py`, with serialization support in `schematics/transforms.py`, role arithmetic in `schematics/role.py`, and polymorphic fields in `schematics/types/compound.py`.

## Requirement Changes

Restore automatic polymorphic dispatch. When no explicit `claim_function` is supplied, `PolyModelType` must use the model classes’ `_claim_polymorphic(cls, data)` classmethods to resolve matching mapping data. This original requirement was omitted in round one and is now required. Support it during direct field conversion, model construction, `import_data` replacement, and conversion of polymorphic fields inside `ListType` and `DictType`. Selected models must retain ordinary conversion, validation, native serialization, and unselected primitive serialization. Keep explicit `claim_function` dispatch and existing fallback paths available. This restoration does not change the named primitive-role retirement boundary.

`Model.to_primitive(role=<nonempty string>)` must raise the built-in `ValueError` instead of returning a named projection. Do not silently ignore the requested role or fall back to an unfiltered result. No exact exception message is required.

This rejection applies regardless of whether the name identifies a declared whitelist, blacklist, explicit allow-all role, or arithmetic-derived role. It also includes explicit `role='default'`. Undefined nonempty role names continue to raise `ValueError`.

The boundary is the public serialization call, not model definition or data preparation. Supported role declarations and otherwise valid model classes must remain usable, and valid input must still construct and validate successfully before serialization is requested. Apply the same rejection to inherited model instances, including selections of inherited and child-added names, and to instances containing direct nested models, lists of models, dictionaries of models, or polymorphic model fields. A valid polymorphic field using `claim_function(field, data)` must still select and validate the appropriate model class.

Do not extend this deletion to `Model.to_native`. Callable roles, empty-string roles, lower-level transform entry points, and other unspecified role input forms are outside the changed contract. Explicit selection of the name `default` is rejected, but this task adds no guarantee about implicit default-role selection.

## Features to Preserve

All other original requirements remain active. Keep the ordinary polymorphic conversion pipeline and its explicit selector path; restoring class-hook selection must coexist with validation and both retained serialization workflows.

Preserve these retirement-adjacent behaviors without named primitive selection:

- On a model without a configured default role, `to_primitive()` and `to_primitive(role=None)` return the same complete primitive dictionary for explicitly populated ordinary fields, even when `Options.roles` declares a restrictive non-default role. Declaring that role does not select it.
- Preserve export-level filtering: `DROP` excludes populated fields; `DEFAULT` includes explicitly supplied `None`; `NOT_NONE` excludes `None` and retains non-`None` values; and `NONEMPTY` excludes an empty list while retaining a nonempty list. Existing per-field export-level precedence over model-level `serialize_when_none` remains unchanged, including the ability of `ALL` to include `None`.
- A field populated through an explicit `deserialize_from` alias retains its value through validation and public field access. Unselected primitive output uses its `serialized_name`. No new alias-precedence rule is introduced.
- Supported timezone-free ISO datetime strings and decimal strings still construct and validate as `DateTimeType` and `DecimalType` values. `to_native(role=None)` returns the corresponding `datetime.datetime` and `decimal.Decimal` values without changing their represented values.
- Declaring roles on a parent and nested child must not interfere with coercion errors. Invalid integer input inside a `ModelType` child raises `DataError` during construction, with the parent field and the failing child field represented in the nested `errors` mapping. No exact error message is required.
- Model validators remain inherited through descendant classes. A validator rejecting negative integer values must continue to accept valid nonnegative values and report rejected values through a field-keyed `DataError`. Choices-constrained fields continue to accept listed values and reject unlisted values during validation.
- Field overrides remain effective. When a child replaces an optional inherited field with `required=True`, full validation accepts missing input on the optional parent and explicit valid input on the child, but rejects missing input on the child with the overridden field identified in `DataError.errors`.

Retain named native filtering and observable whitelist arithmetic. Adding a whitelist expands the selected field set; subtracting a whitelist narrows it. Through `to_native(role=<declared name>)`, the original role must retain its original filtering effect, the expanded role must include the added fields, and the narrowed role must omit the removed fields. This contract concerns returned dictionaries, not role-object iteration, internal attributes, concrete classes, or representation.

Apart from the explicitly required class-hook restoration, existing APIs outside this targeted retirement retain their current semantic boundaries; this task does not introduce broader conversion, parser, or input-type guarantees.

## API Contract

Keep the public signatures `Model.to_primitive(self, role=None, app_data=None, **kwargs)` and `Model.to_native(self, role=None, app_data=None, **kwargs)` available.

For `to_primitive`, an explicitly supplied nonempty string role produces no result and raises built-in `ValueError` at that call. This is true even when the requested view would include every field. Role declaration, construction, and validation must not be rejected merely because a later primitive serialization request would be unsupported.

With omitted role or explicit `None`, primitive serialization remains dictionary-valued within the unselected boundary described above and retains existing field conversion, output naming, and export-level behavior. No new dictionary-ordering rule is introduced.

`to_native` remains dictionary-valued and supports the retained declared-name filtering workflows as well as unselected native values. The primitive-only rejection must not reject those valid native calls.

`PolyModelType(model_specs, claim_function=None)` restores automatic class-hook selection for mapping data when no custom selector is provided. Its conversion returns an instance of the selected model, including through model fields, list items, dictionary values, and `import_data` replacement. Supplying a custom `claim_function` retains the existing explicit-selector behavior.

`Model.validate(partial=False, convert=True)` retains full required-field checking by default; `partial=True` skips required-field checks. Validation failures continue to use public `DataError` with relevant field keys in `errors`, rather than the primitive-role rejection error.
