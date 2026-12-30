## Task Description

Retire lazy-schema interchange and external-validator generation while preserving lazy schemas for runtime modeling. Applications may continue using lazy schemas for parsing, formatting, conditions, and updates, but must provide a separate concrete schema for DTO export, JSON Schema export, or Zod validator generation.

Make this a deliberate input-capability removal with explicit errors. Keep the public conversion APIs and their supported concrete-schema behavior available. Do not remove lazy construction or runtime resolution, and do not substitute incomplete output or uncontrolled recursion for rejection.

## Requirement Changes

The following conversion boundaries must reject lazy schemas or reference-bearing DTO attributes:

- Constructing `SchemaDTO` through `itemSchema.build(SchemaDTO)` must throw `DynamoDBToolboxError` when conversion encounters a lazy schema. This applies to both nonrecursive lazy wrappers and recursive structures, including lazy schemas nested within concrete containers. Rejection occurs during construction, not later during `toJSON()` or serialization.
- `fromSchemaDTO` must throw `DynamoDBToolboxError` when attribute conversion encounters a bare node with a string-valued `$ref`. A matching entry in root `$schemaDefs` does not make the reference acceptable. Reject both recursive references and nonrecursive references to concrete schemas, including references nested within maps, lists, record elements, `anyOf` alternatives, and nested item attributes. Rejection must occur during deserialization, before returning a schema or invoking a parser.
- `schema.build(JSONSchemer).formattedValueSchema()` must throw `DynamoDBToolboxError` when conversion encounters lazy. This includes a lazy root, a nonrecursive lazy attribute inside a concrete map, and lazy elements in recursive map/list structures.
- `schema.build(ZodSchemer).parser()` and `.formatter()` must each throw `DynamoDBToolboxError` during generation when traversal encounters lazy. Both modes must reject lazy roots and nested lazy schemas, whether recursive or nonrecursive. Returning a validator that fails only when subsequently used is insufficient.

The JSON Schema and Zod rejection behavior must not depend on callers first invoking `check()` or `resolve()`. Previously resolving a wrapper does not turn that wrapper into an acceptable concrete conversion input.

Do not silently inline or omit lazy attributes, return `undefined`, emit malformed exports, or overflow recursion. The removal is at the conversion boundary, not at lazy-schema construction or ordinary runtime action invocation.

## Features to Preserve

Keep `lazy()` and its existing builder interface. A lazy schema retains type `'lazy'`; `resolve()` returns the inner schema by identity and caches successful resolution so repeated calls execute the thunk only once. Public `check()` must reject an invalid thunk result with `DynamoDBToolboxError` carrying code `schema.lazy.invalidResolution`. Checking supported self-referencing and mutually recursive schemas must continue to terminate successfully.

Preserve the existing builder semantics for `required`, `optional`, `hidden`, `key`, `savedAs`, and `clone`. In particular, `optional()` sets requiredness to `'never'`, `key()` marks the schema as a key and makes it required `'always'`, and cloning with property overrides retains properties not overridden.

Runtime `Parser` and `Formatter` remain independent of the retired exports. They must continue to operate through lazy roots and lazy attributes in recursive map/list and item schemas. Parsing with `{ fill: false }` must retain supported nested data and reject invalid nested values through the existing error family. Formatting must retain the supported recursive data behavior. An optional lazy wrapper's `putDefault` must still supply its configured value during ordinary parsing; wrapper-level properties continue to govern attribute defaults.

Preserve adjacent runtime operations: `Finder` must continue resolving direct and nested paths through lazy references, including repeated recursive levels, without looping. `ConditionParser` must continue generating equality conditions for direct attributes and attributes within lazy-resolved maps. Lazy map alternatives must continue participating in `anyOf` discriminator analysis and runtime parsing. Entity `UpdateItemCommand` generation through lazy map references must continue producing a string update expression containing `SET` and populated expression attribute names.

Concrete-schema conversions remain supported. An inline item containing string attributes and lists of strings must still serialize to a DTO, deserialize, and parse matching data. Concrete string JSON Schema conversion must identify the string type. Concrete string Zod parser and formatter generation, called without options, must still return validators that accept strings unchanged and reject numbers.

## API Contract

Keep `lazy`, `SchemaDTO`, `fromSchemaDTO`, `JSONSchemer`, `ZodSchemer`, `Parser`, and `Formatter` available from their existing public schema and action modules. This task narrows accepted conversion inputs; it does not delete the containing APIs.

For accepted concrete item schemas, `SchemaDTO` continues exposing an item DTO with attributes, and `toJSON()` or JSON serialization continues producing input suitable for inline reconstruction.

Retain the public deserialization boundary `fromSchemaDTO(schemaDTO: ItemSchemaDTO & { $schemaDefs?: Record<string, ISchemaDTO> }): ItemSchema`. Supported inline DTOs must return an item schema that parses matching data, both when `$schemaDefs` is absent and when it contains an unused valid definition. Merely supplying unused definitions is not grounds for rejection. No additional metadata-retention, storage-identity, or arbitrary unused-definition validation requirement is introduced.

Unknown string-valued bare references remain rejected with `DynamoDBToolboxError`, even without definitions. All newly retired conversion inputs use that same existing exception family. No new exception export, exact error message, reference-path metadata, or new error code is required for conversion rejection.

Internal reference caches, counters, helper exports, import aliases, generated reference identifiers, and exact generated Zod subtypes are not contractual. Preserve existing supported concrete conversions and runtime behavior without retaining machinery solely for the removed lazy export or reference reconstruction capability.
