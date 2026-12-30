## Task Description

Make conditional-option dependencies advisory at the `object()` completion boundary. Dependency metadata must continue to guide option discovery, while applications decide which explicitly supplied combinations their business rules permit.

An otherwise valid, explicitly supplied dependent option must no longer fail solely because its `dependsOn.required` condition is unsatisfied. Apply this policy to synchronous and asynchronous object completion, both for direct `complete()` callers and through public parsing functions, including parsers with genuinely asynchronous children. Retain conditional-option constructors, metadata, option recognition, and value validation. This is a focused retirement of dependency enforcement, not a removal or redesign of conditional-option support.

## Requirement Changes

Remove dependency-based rejection of otherwise valid supplied dependent options. A missing prerequisite, an independently valid but unequal prerequisite value, an unsatisfied compound condition, or a nonexistent dependency reference must not independently invalidate supplied input. This includes nonempty `anyOf` conditions with no satisfied alternative, partially satisfied `allOf` conditions, and empty `anyOf` conditions. Missing intermediate prerequisites in dependency chains must not reintroduce rejection.

When a string-valued prerequisite is explicitly supplied as an empty string, preserve that string and the successfully parsed dependent value instead of rejecting the combination for an unmet presence condition. This does not change Boolean-option syntax or the effect of falsy values on retained non-required discovery.

Apply the same acceptance policy through `requiredWhen()` and `conditionalOption()` configured with `required: true`. Keep these helpers usable with string references, equality conditions, Boolean dependent flags, and compound conditions. Neither construction-time rejection nor unavailable exports may substitute for the retired completion failures. No replacement dependency error or diagnostic wording is required for combinations that now succeed.

Ordinary required options remain required independently of conditional metadata. Supplying a dependent option does not excuse omission of a separate ordinary required value-taking option. Do not broaden unrelated wrapped-state, annotation, or dependency-source behavior.

## Features to Preserve

Preserve explicit-input acceptance for non-required dependent options even when unmet prerequisites hide them from discovery. `optionalWhen()` must accept explicitly supplied dependent values with or without an enabling option. Satisfied presence, equality, disjunction, and conjunction configurations must continue to succeed and return their parsed values through direct options and helpers. Supplying an option governed by an empty `allOf` remains valid.

For non-required dependencies, with `required` omitted or false, preserve the following suggestion behavior in public plain-state contexts with no pending tokens and options not terminated:

- Presence-dependent options are hidden when their prerequisite is absent and available when it has a satisfying value.
- Equality-dependent options are available for a matching value, but hidden for absent or unequal values.
- Boolean disjunctions expose the dependent option when either prerequisite is true and hide it when neither is true. Boolean conjunctions require both prerequisites and remain hidden in empty or partially satisfied contexts.
- Empty `anyOf` hides the dependent option; empty `allOf` exposes it. A nonexistent reference remains unsatisfied in empty contexts and contexts populated only with existing fields.
- Unrelated ordinary options remain available. CLI flag references, including aliases, resolve to their object keys even when the key differs from the flag spelling. Preserve this resolution through `withDefault()` and `optionalWhen()`. Non-required `conditionalOption()` conjunctions retain partial-versus-fully-satisfied discovery.

Dependency metadata in usage terms must remain effective through wrapping. For contextual help, preserve a non-required dependent wrapped with `withDefault()` whose prerequisite is an ordinary required value-taking option: before the prerequisite is supplied, its own entry remains visible and the dependent entry is hidden; afterward, both entries are visible. The dependent entry must also be available through `getDocFragments()` when the prerequisite has an available successful wrapped parser state.

Preserve help absence and presence through `optionalWhen()` with a required value-taking prerequisite without a default. For non-required `conditionalOption()` conjunctions of such prerequisites, hide the dependent help entry when only some prerequisites are supplied and expose it when all are supplied. These requirements do not extend Boolean suggestion-satisfaction rules to help filtering. No additional state representations or new section ordering are required.

This task specifies neither hiding nor exposure for unsatisfied `required: true` options, including those created with `requiredWhen()`; do not extend the non-required visibility requirements to them.

Preserve ordinary failures for undeclared choice values, missing option values, unknown options in objects of declared options, and joined values supplied to Boolean flags. Invalid conditional values must still fail in synchronous and asynchronous parsing, preserving configured `errors.invalidValue` diagnostics; rejection may occur during parsing or completion. When a supplied conditional option references an omitted ordinary required value-taking option, ordinary validation must still fail, and the default missing-option diagnostic must identify the required CLI option. Existing custom messages remain unchanged and need not include its name. No additional exact diagnostic wording is required.

Options without `dependsOn` retain their string and Boolean results, descriptions, and `hidden: false` behavior. Preserve conditional-option integration with subcommands, repetition, short-flag references, satisfied chains, and mutually referencing options supplied together. Existing shell-completion, combinator, duplicate-option, annotation, and dynamic dependency-source behavior remains outside this retirement.

## API Contract

Retain public entry points under `@optique/core/primitives`, `@optique/core/constructs`, `@optique/core/modifiers`, `@optique/core/valueparser`, and `@optique/core/parser`. Preserve existing types, supported condition forms, and callable forms of `option()`, labeled and unlabeled `object()` with their existing options, `withDefault()`, `requiredWhen()`, `optionalWhen()`, `conditionalOption()`, `string()`, and `choice()`. No replacement API is needed.

`parseSync(parser, args, options?)` returns `Result<T>` directly for synchronous parsers. `parseAsync(parser, args, options?)` accepts synchronous or asynchronous parsers and returns `Promise<Result<T>>`. Mode-dispatched `parse(parser, args, options?)` returns a direct result for synchronous parsers and a promise for asynchronous parsers.

Successful whole-parser results retain `success: true` and `value`; retained failures use `success: false` and a structured `Message` in `error`. Object results retain every declared parser-object key and each child's completed value, including keys completed to explicitly configured `undefined`. Preserve configured defaults and ordinary Boolean-option results of false when omitted and true when supplied. Do not introduce defaults, alter successfully parsed prerequisite values, or impose a new exact default on an omitted intermediate conditional child.

Keep the public `Parser` protocol for parsing, completion, suggestions, and documentation. Direct object completion retains its mode-dependent `ValueParserResult` or promise contract. Synchronous suggestions remain iterable and asynchronous suggestions asynchronously iterable. `getDocFragments()` returns `DocFragments`; `getDocPage()` retains its mode-dependent document-or-undefined contract. No new suggestion ordering, concrete iterable container, property-enumerability, property-descriptor, private-storage, or internal-alias requirement is introduced.
