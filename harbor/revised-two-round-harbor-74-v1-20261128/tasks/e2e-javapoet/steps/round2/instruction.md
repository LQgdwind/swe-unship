## Task Description

Complete the deferred `NameAllocator` identifier normalization and update JavaPoet in package `com.squareup.javapoet` to stop automatically wrapping method and constructor declaration signatures according to line width.

The first-round library retained name allocation for identifier-shaped suggestions, including keyword handling, collision avoidance, and tag lookup, but deferred normalization of arbitrary suggestions. Implement that deferred functionality now. Separately, generated sources are now consumed by a downstream formatter, so changes in type-name lengths or parameter lists should no longer cause JavaPoet to introduce signature continuation lines.

The signature change is a formatting change, not a removal of declaration-building support. Keep the existing public builders and declaration contents intact. Apply it both to standalone `MethodSpec.toString()` output and to declarations rendered inside a `JavaFile`. Preserve body formatting, indentation, type qualification, and import handling.

## Requirement Changes

Implement the deferred normalization used by `NameAllocator.toJavaIdentifier(String)` and by both `newName` overloads:

- Preserve legal Java identifier parts, including legal Unicode characters.
- Replace each code point that is not a legal Java identifier part with `_`.
- If the initial code point is a legal identifier part but not a legal identifier start, prefix `_` before retaining that code point.
- Normalize suggestions before applying the existing keyword and collision suffixing rules. Distinct suggestions that normalize to the same spelling must therefore participate in the same collision handling.
- When allocating with a tag, return the normalized, disambiguated name and make that same name available through `get(tag)`.

Direct identifier conversion and allocation have different responsibilities: `toJavaIdentifier` performs normalization; `newName` additionally applies the existing keyword and uniqueness rules. Do not replace or remove the allocation behavior already supported in round one.

Retire the automatic 100-column wrapping requirement for method and constructor signatures. For supported declaration inputs without explicit embedded declaration newlines, render the complete signature on one physical line regardless of its length. This behavior is unconditional: do not introduce a wrapping option, replacement builder, or configuration prerequisite.

The single-line contract includes modifiers, type-variable declarations and bounds, return types, method or constructor names, the complete parameter list, and the complete `throws` clause. Long generic return types, nested generic parameters, wildcard-bearing parameters, multiple type-variable bounds, inline parameter annotations, and final varargs parameters must remain fully represented without width-dependent continuation lines. Empty parameter lists remain `()` even when the declaration head is long.

Preserve ordinary signature spacing and punctuation:

- No extra space appears immediately inside the parameter-list parentheses.
- Parameters and declared exceptions retain comma-space separators and their existing order.
- The `throws` keyword and its exception types remain separated by ordinary spaces on the signature line.
- Inline parameter annotations remain before their parameter types, and varargs retain `...` rather than reverting to array brackets.
- For concrete declarations, the opening body brace stays on the signature line, preceded by the ordinary separating space.

Only automatic signature continuations are being removed. Do not flatten explicit statement or control-flow newlines, strip declaration contents, shorten types to avoid long lines, truncate output, or reject previously accepted declarations because of their length. Documentation and declaration annotations retain their existing placement outside the signature itself.

## Features to Preserve

Short declarations retain their existing output. A method without an explicit return type renders `void`; explicit return types, modifiers, parameters, and exception declarations retain their current semantics. Standalone constructors continue to use the placeholder name `Constructor`, while constructors in enclosing types retain their existing naming behavior. Abstract and native methods retain their existing semicolon termination rather than acquiring a concrete body.

Preserve concrete body layout: statements are indented one level, `addStatement` appends a semicolon and newline, nested control-flow bodies retain their indentation, and closing braces retain their existing placement. `CodeBlock` control-flow rendering continues to close and reopen branches with ordinary `} else {` formatting. Empty concrete bodies retain a newline after the opening brace, a closing brace on its own line, and a final newline.

Standalone rendering continues to use fully qualified type names. Rendering through `JavaFile` remains import-aware, including ordinary lexicographic import sorting, qualification and collision rules, package layout, enclosing indentation, blank lines, and the final newline. A custom indentation unit continues to apply throughout the file. Embedding a long declaration changes its automatic signature layout, not its surrounding compilation unit or import decisions.

Generic field declarations and inheritance headers are outside this retirement and retain their existing rendering. Preserve the other original library obligations, including type-name modeling, annotations, specification builders, and `CodeBlock` semantics.

For `NameAllocator`, retain unchanged suggestions when they are free and legal, append underscores until allocated names are unique, retain keyword suffixing, and preserve existing tag lookup and error behavior. Adding normalization must not discard the keyword, collision, or tag behavior that already worked for identifier-shaped suggestions.

## API Contract

Keep the existing public interfaces and fluent builder behavior. No new public entry point is required.

`MethodSpec.methodBuilder(String)` and `MethodSpec.constructorBuilder()` continue to return builders supporting the existing operations, including `addModifiers`, `returns`, `addParameter`, `addTypeVariable`, `addException`, `varargs`, `addStatement`, and control-flow construction. `build()` returns a `MethodSpec`; `MethodSpec.toString()` returns its complete rendered declaration as a `String`.

`ParameterSpec.builder(TypeName, String)` and the existing parameter and annotation APIs remain available. Parameter annotations, modifiers, types, names, ordering, and varargs rendering must survive the signature-layout change.

`JavaFile.builder(String, TypeSpec)` continues to construct compilation units through its existing builder, and `JavaFile.toString()` returns the complete source as a `String`. The single-line signature behavior applies inside compilation units as well as to standalone declarations.

`new NameAllocator()` remains available. Static `String toJavaIdentifier(String suggestion)` returns the normalized spelling. `String newName(String suggestion)` and `String newName(String suggestion, Object tag)` normalize before allocating a unique, non-keyword name. `String get(Object tag)` returns the name allocated for that tag. Preserve the existing behavior for repeated allocations, reused tags, and unknown tags; this task introduces no new null-input or empty-input error contract.

Accepted long declarations must remain accepted and render completely. No new error type or error message is specified, and the signature change does not broaden malformed-input acceptance. The retirement concerns automatic width-dependent signature layout, not arbitrary explicit newlines supplied through other existing formatting APIs or unrelated wrapping behavior.
