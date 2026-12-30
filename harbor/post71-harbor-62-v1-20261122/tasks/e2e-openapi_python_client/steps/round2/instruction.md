## Task Description

Change `pyclientgen` so generated object models are declared-field data transfer objects rather than extensible dictionaries. Retire unknown-property storage, retransmission, and the model-instance mapping facade while preserving ordinary constructors, declared attributes, value equality, and typed declared-field serialization.

Valid object schemas must continue to generate usable, importable models through the public generated package. An `additionalProperties` declaration must not become a fatal document error merely because its former unknown-field handling is removed.

## Requirement Changes

`from_dict` must discard undeclared JSON keys. Subsequent serialization must contain only declared properties, with existing conversions and omission rules. A model with no declared properties serializes to an empty dictionary, including after decoding unknown entries. Do not replace the retired storage with another container or hidden passthrough mechanism.

Remove the generated unknown-field attribute `additional_properties` and enumeration property `additional_keys`, and retire instance item lookup, item assignment, and membership testing. Ordinary declared attribute access and dictionary operations on `to_dict()` results remain supported.

Apply this boundary to fieldless and populated object models with omitted `additionalProperties`, explicit `true`, explicit `false`, and schema-valued declarations, including string-valued and object-valued declarations. Preserve declared values when discarding unknown content. Apply the boundary independently to parents and nested generated objects, whether inline or referenced. Models formed through `allOf` must retain their merged declared properties.

A schema-declared field whose Python name is `additional_properties` or `additional_keys` remains an ordinary field, with its existing constructor, annotation, requiredness, defaults, equality, and serialization behavior. Neither name may capture or enumerate undeclared entries.

The declared-only boundary must reach outgoing JSON, URL-encoded form, and multipart payloads through both synchronous and asynchronous endpoints. Unknown entries decoded into request models must never reach transport payloads. Declared scalar values, date conversion, and structured content inside declared `Any` fields remain intact.

This task does not require deleting parser classes, internal schema representations, or unused import aliases. An auxiliary class generated solely for an object-valued additional-property declaration need not remain. No new validation guarantee is introduced for unknown values or malformed additional-property declarations.

## Features to Preserve

Preserve existing behavior outside the retired capability, particularly these model and client workflows:

- Declared constructors, value equality, original JSON names, and class-level string annotations remain available. Scalar types retain `bool`, `str`, `float`, `int`, `None`, and `Any` annotations. Optional annotations include `Unset`; union-member order and forward-reference quoting are not significant.
- Missing required JSON fields raise `KeyError`. Optional fields without defaults use `UNSET` when omitted and are excluded from serialization. Constructor defaults retain their existing type conversions and explicit overrides. This does not require `from_dict` to substitute constructor defaults for absent JSON fields. Free-form storage remains excluded from constructor parameters unless the name denotes a declared field; its rejection exception type is unspecified.
- A declared empty-schema `Any` value retains its arbitrary nested dictionary content. Unknown-property removal must not recursively scrub that value, and no object-identity guarantee is required. Referenced objects, including fieldless objects and reference chains, remain generated model instances rather than raw dictionaries. Inline objects and `allOf` retain typed construction and roundtrips.
- Preserve declared arrays, `prefixItems`, unions, enum naming and `x-enum-varnames`, nullable enums, constants, and defaults. `prefixItems` retains list conversion with a union of element types, not positional tuple validation. Preserve required-property object-union disambiguation, object/scalar shape discrimination, and flattened nested unions.
- Preserve ISO date/date-time and UUID conversions and unknown-string-format fallback to plain strings. Preserve Google-style model descriptions and Attributes entries, including names, descriptions, colons, and types matching attribute annotations. Endpoint descriptions, parameter/body Args documentation, exclusion of `client` from Args, and parsed-success type naming in Returns remain supported without imposing union order.
- Preserve generated package layout, model/enum exports, class/module overrides, and configured field prefixes. Preserve keyword-only `sync`, `sync_detailed`, `asyncio`, and `asyncio_detailed` calls; path-segment escaping; unset-query omission; enum-value and list query serialization; and declared request bodies. JSON uses `json`, URL-encoded forms use `data`, and multipart uses `files` with original field names. Multipart scalar parts retain byte content, no filename, and `text/plain`; declared file uploads retain filename and MIME type. Request Content-Type must match the media type, without requiring header-name capitalization or multipart-field order.
- Preserve injected synchronous/asynchronous transports and cached getters. For clients whose transports have not yet been created, `with_headers`, `with_cookies`, and `with_timeout` return distinct updated clients retaining the base URL; header/cookie updates leave the original configuration unchanged. Preserve synchronous default Bearer authentication and configurable authentication header/prefix behavior for both transports.

Preserve JSON and YAML document/configuration input, exactly one path or URL source, and URL loading from a local server. Existing output directories must be rejected without overwrite and their contents left intact; overwrite must allow usable generation. Configured post-hooks run in the output directory, an empty list disables them, and missing commands produce nonfatal warnings unless `--fail-on-warning` is enabled.

Preserve explicit `poetry`, `setup`, `none`, `pdm`, and `uv` metadata workflows: title-derived project/package naming, document-derived version, applicable runtime dependencies, and existing project artifacts. Metadata is semantic TOML, not a particular key-quoting style. Package-only mode emits no project metadata.

Malformed JSON/YAML, invalid or incomplete OpenAPI documents, and Swagger documents remain fatal with the existing diagnostic categories. Mixed-type enums and arrays lacking both `items` and `prefixItems` remain named warnings, with unusable schemas omitted and valid siblings usable. Circular reference chains reached through properties must be reported with a diagnostic containing `Circular` while generation completes. `--fail-on-warning` retains its nonzero-exit behavior.

## API Contract

`Model.from_dict(...)` remains a public classmethod returning a model instance. Positional invocation remains supported; no parameter-name or reflection-signature requirement is introduced. Accept `Mapping` inputs, including read-only mappings, and reject non-mappings, including for fieldless models. No particular rejection exception or input-mutation policy is standardized.

`instance.to_dict()` returns a dictionary using original JSON names, declared-property conversions, and existing `UNSET` omission rules. Nested generated models follow the same declared-only boundary. No dictionary-key ordering guarantee is introduced.

The retired surface has these observable results, including for `additionalProperties: false` models:

- Accessing `instance.additional_properties` or `instance.additional_keys` raises `AttributeError` unless that name denotes a schema-declared field.
- `instance[key]`, `instance[key] = value`, and `key in instance` raise `TypeError`.

These are behavioral requirements, not prescriptions for special-method definitions.

Ordinary enum mode, including `literal_enums: false`, decodes declared values and constructor defaults to actual enum members, serializes their values, and rejects invalid decoded values with `ValueError`. `literal_enums: true` retains Literal aliases, raw-value decoding, and its existing `TypeError` rejection boundary. Invalid declared constants retain `ValueError` rejection.

Parsed endpoint calls return the documented parsed value; detailed calls return `Response` with an actual `http.HTTPStatus` status, raw byte content, headers, and parsed value in synchronous and asynchronous operation. Documented error responses retain declared parsing. Undocumented statuses yield `None` by default; `raise_on_unexpected_status=True` raises `errors.UnexpectedStatus`.

Generation failures, missing public exports, and import failures are not substitutes for removing the unknown-property API.
