## Task Description

Complete the deferred external-source resolution functionality and retire opt-in reference-configuration schema validation from the `com.lattice.config` library. Applications will perform schema validation outside the library while continuing to use typed configuration access, substitution resolution, immutable configuration values, and JavaBean binding.

The first-round library deferred external-source resolution through the declared `resolveWith` APIs, while retaining ordinary resolution and reference-schema validation. This round implements the deferred functionality and independently retires the reference-schema validation operation. Keep the library compatible with Java 8, written in plain Java without third-party dependencies.

This is a narrowly scoped capability change. Do not redesign the public configuration API or remove validation needed by JavaBean binding.

## Requirement Changes

Implement both `Config.resolveWith(Config source)` and `Config.resolveWith(Config source, ConfigResolveOptions options)`. They resolve substitutions in the receiving configuration using `source` as the configuration lookup root instead of the receiver. A conflicting value in the receiver must not override the source's substitution value, and a receiver-local value must not satisfy a substitution absent from the source. Preserve the receiver's unrelated values; this operation is resolution against a source, not a merge that imports all source fields.

The overload without options uses `ConfigResolveOptions.defaults()`. The options overload must honor the existing resolution options. Support nested lookup paths and preserve the substituted value's type, including object, list, and null values. Missing optional substitutions retain the existing disappearance semantics. Missing required substitutions raise `ConfigException.UnresolvedSubstitution` by default; allowing unresolved substitutions retains unresolved references with the existing partial-resolution behavior. Neither input configuration is mutated.

Retire reference-config schema validation at `void Config.checkValid(Config reference, String... restrictToPaths)`, but retain its existing public declaration so callers still compile. Supported ordinary invocations must throw `java.lang.UnsupportedOperationException` instead of performing the former validation operation. This applies whether the configurations would previously have passed or failed validation, whether validation is unrestricted or restricted to valid paths, and when the subject contains unresolved substitutions. Unsupported-operation rejection replaces the former unresolved-subject precondition error. No particular exception-message text is required.

The retired operation no longer provides reference-path checking, validation-problem reporting, type-compatibility comparison, or path-restricted schema validation. This retirement does not remove `ConfigException.ValidationFailed`, change typed-getter errors, or disable bean-property validation. No broader removal of validation helpers or internal interfaces is required, and no additional contract is introduced for invalid argument combinations.

## Features to Preserve

Preserve existing behavior outside the retired operation and the restored external-source functionality:

- JavaBean binding through the two-argument `ConfigBeanFactory.create` remains functional. Public beans with a public no-argument constructor and standard getters and setters must continue to bind scalar integer, long, double, boolean, and string properties. Preserve numeric-string and boolean-string coercions, integer-to-double conversion, typed lists, enums and enum lists, `java.time.Duration` and `ConfigMemorySize` properties, and hyphenated-key mapping to camelCase properties. When both key spellings are supplied, retain the existing camelCase preference. Unknown configuration keys remain ignored by default.
- Required bean properties must still be checked for absence. Missing required properties, including enum and `java.time.Duration` properties, raise `ConfigException.ValidationFailed`; their presence checks must not depend on whether the property has a coarse configuration value-type mapping. Supplied values must still bind normally. Invalid enum names retain `ConfigException.BadValue` behavior.
- Typed getters retain their conversions and distinct failures. For integer access, an unset path raises `ConfigException.Missing`, an explicit null raises `ConfigException.Null`, and an incompatible object or nonnumeric string raises `ConfigException.WrongType`. `Null` remains a subtype of `Missing`, and malformed paths retain `ConfigException.BadPath`. Preserve numeric narrowing toward zero, range rejection, typed-list access, empty lists, nested navigation, null-presence queries, and leaf-entry enumeration excluding nulls.
- Ordinary substitution resolution remains independent of schema validation. Preserve required and optional references, transitive and final-value lookup, self-reference look-back, override hiding, object/list substitutions, and cycle errors. Retain the existing distinction between cycle diagnostics and ordinary missing-reference diagnostics.
- Partial resolution must leave unresolved references in place, keep unrelated resolved values readable, report incomplete resolution through `isResolved()`, and raise `ConfigException.NotResolved` when an unresolved value is accessed.
- Preserve HOCON parsing, strict JSON parsing, properties conversion, concatenation, fallback merging, and immutable transformations, including existing precedence, ordering, optional-substitution, parse-error, and incompatible-concatenation boundaries.
- Preserve value construction, recursive unwrapping, numeric equality, immutable object/list interfaces, the distinction between a `ConfigObject` and its `Config` view, rendering round trips, and numeric-key ordering in concise rendering. Retain path quoting and joining/splitting, enum access, and duration, period, and memory-size conversion APIs with their existing units and error behavior.

## API Contract

All relevant public APIs remain under `com.lattice.config`:

- `Config resolveWith(Config source)` and `Config resolveWith(Config source, ConfigResolveOptions options)` return the receiver's configuration resolved against the supplied configuration lookup root, subject to the existing resolution options and errors. They must no longer reject use merely because external-source resolution was deferred.
- `void checkValid(Config reference, String... restrictToPaths)` remains callable but throws `java.lang.UnsupportedOperationException` for the supported ordinary invocations described above. It provides no validation result or collected validation problems.
- `static <T> T ConfigBeanFactory.create(Config config, Class<T> clazz)` returns the requested bean populated from the resolved configuration, or raises the existing applicable binding exception. Required-property validation remains separate from the retired reference-schema operation.
- `Config resolve(ConfigResolveOptions options)` continues to support partial resolution with `ConfigResolveOptions.defaults().setAllowUnresolved(true)`. `boolean isResolved()` remains false while unresolved substitutions remain; getters reject those unresolved values without blocking unrelated resolved values.

Preserve adjacent public declarations and their established return and exception contracts. No new bean option, replacement schema-validation API, or public implementation interface is required.
