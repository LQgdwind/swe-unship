## Task Description

Update Griffe in two focused ways: add overload collection to the static visitor, and retire Google-style structural interpretation through `Docstring.parse` while continuing to accept Google-tagged documentation.

Overload declarations must become available alongside their implementation without replacing its signature or documentation. Google-style documentation must remain available as complete cleaned text, leaving structural interpretation to downstream documentation renderers.

Keep the surrounding Python API extraction functionality intact. This is not a replacement docstring parser or a general overhaul of the object model.

## Requirement Changes

Add the originally deferred overload-collection functionality:

- Collect overloaded function declarations at module and class scope and attach them, in source order, to the corresponding implementation `Function` through its `overloads` field.
- Recognize overload decorators resolving to `typing.overload` or `typing_extensions.overload`, including import aliases.
- Preserve each declaration's signature information, including parameter annotations, parameter kinds, defaults, return annotations, and decorators. Support both synchronous and asynchronous definitions.
- Keep the implementation's own signature and documentation separate from those of its overload declarations. The implementation remains the accessible module or class member.

Retire Google structural interpretation only at the `Docstring.parse` boundary:

- For nonempty Google-style documentation containing a summary and documented blocks, return exactly one text section containing the complete cleaned documentation. This applies to individual blocks and documentation containing multiple blocks.
- Preserve headers, descriptions, type text, example contents, indentation within the cleaned value, blank lines, and their ordering as part of that text. Do not emit separate structured Google sections.
- Cover the documented Google block forms: `Args:`, `Returns:`, `Raises:`, `Yields:`, `Receives:`, `Attributes:`, `Warns:`, and `Examples:`. Named return, yield, and receive entries using `name (type): description` remain intact as text rather than becoming structured entries.
- Apply this behavior whether Google is selected when constructing the `Docstring`, supplied explicitly to `parse(parser="google")`, or configured on the static visitor for attached documentation.
- Continue accepting the Google selection. Valid documented inputs must not fail merely because that style was selected, and their documentation must not be discarded.

The retirement is limited to the returned interpretation at this boundary. It does not require removing shared section models or enum members, changing the separate `parse_google` convenience function, redesigning automatic style detection, or adding stricter rejection behavior. No new behavior is specified for empty documentation or undocumented parser options.

## Features to Preserve

Preserve all original requirements except the Google structural interpretation explicitly retired above; implement the deferred overload requirement as described here.

In particular:

- Preserve docstring storage normalization. `Docstring.value` continues to use the existing `inspect.cleandoc(value.rstrip())` normalization, and `Docstring.lines` continues to return `value.split("\n")`. Parsing must not replace the stored documentation with a fragment or summary.
- Preserve NumPy parsing, including recognition of underlined Parameters, Returns, and Raises sections and retention of parameter names, annotations, descriptions, and ordering.
- Preserve Sphinx parsing, including parameter/type, return/type, and raises directives and their structured results.
- Preserve static extraction of modules, classes, functions, attributes, imports, decorators, annotations, defaults, return annotations, and attached documentation. A Google parser configuration must not interfere with extracting a function's signature or storing its complete docstring.
- Preserve ordinary function and decorator extraction while adding overload grouping. An implementation following overload declarations remains a function with its own documentation.
- Keep the shared `DocstringSectionKind` vocabulary available with its existing values: `text`, `parameters`, `returns`, `raises`, `warns`, `yields`, `receives`, `examples`, `attributes`, `deprecated`, and `admonition`.
- Keep existing public object-model APIs, expression handling, serialization, loading, and breaking-change detection intact outside the specified changes.

The environment remains offline. Do not install dependencies or make network calls; retain the standard-library-only runtime requirement.

## API Contract

`Docstring(value, parser="google", parser_options={}).parse()` must accept nonempty Google-style documentation containing a summary and documented blocks and return a `list[DocstringSection]` of length one. Its sole section must have `kind == DocstringSectionKind.text` and `value == docstring.value`, where `docstring` is the object being parsed. Equality is against the entire cleaned value, not just the introductory text or selected blocks.

`Docstring(value, parser_options={}).parse(parser="google")` must provide the same result. Explicit Google selection must use this text-only behavior rather than the previous Google structural interpretation.

For objects produced by `temporary_visited_module(code, docstring_parser="google")`, attached docstrings must retain their complete cleaned values. Calling their `parse()` method must return the same single-text-section representation. Their owning objects must retain their extracted signatures and other model information.

Calls selecting `"numpy"` or `"sphinx"` must continue returning their existing structured section representations; they must not be routed into the Google text-only behavior.

For module-level functions and class methods with recognized overload declarations followed by an implementation, the implementation's `Function.overloads` must expose the declaration `Function` objects in source order. Each declaration retains its own signature and decorator information, while the implementation retains its independently extracted parameters, return annotation, and docstring. These signature-collection rules also apply when the implementation's attached documentation is configured for Google parsing: collecting overloads and retaining Google documentation as text must work together.

No new error or rejection contract is introduced for overload collection. Preserve existing errors and behavior outside the changes described above.
