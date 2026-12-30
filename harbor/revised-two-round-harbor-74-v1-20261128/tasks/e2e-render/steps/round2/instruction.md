## Task Description
Update the existing `render` command-line template engine in two focused ways: implement the original `phone2numeric` filter, which was deferred from the first round, and retire the built-in `linebreaks` and `linebreaksbr` filters.

These are separate changes. `phone2numeric` becomes supported; the two newline-to-HTML formatters become unsupported. Applications should prepare paragraph and line-break markup before rendering rather than use the template engine as a text-to-HTML formatter.

Keep the renderer implemented in Go using only the standard library, with no third-party modules. Provide a `setup.sh` in the working directory that builds the executable at `/app/render`.

This is not a redesign of template syntax, ordinary text handling, escaping, or other filters. Preserve all original requirements other than the explicitly retired formatting capabilities.

## Requirement Changes
Implement `phone2numeric` as a supported filter on strings. Convert ASCII letters case-insensitively using the standard telephone keypad mapping:

- `A–C` and `a–c` → `2`
- `D–F` and `d–f` → `3`
- `G–I` and `g–i` → `4`
- `J–L` and `j–l` → `5`
- `M–O` and `m–o` → `6`
- `P–S` and `p–s` → `7`
- `T–V` and `t–v` → `8`
- `W–Z` and `w–z` → `9`

Leave all other characters unchanged by the conversion, including existing digits, punctuation, whitespace, newlines, and non-ASCII characters. Empty input remains empty. This is a string transformation, not telephone-number validation or normalization.

Support `phone2numeric` in output expressions, in ordinary left-to-right filter chains, and through `{% filter phone2numeric %}…{% endfilter %}`. Apply the normal escaping rules to its result: default HTML autoescaping remains active, a preceding `safe` remains effective through the filter, and an enclosing `{% autoescape off %}` region permits raw output.

Retire both `linebreaks` and `linebreaksbr` as built-in filters. Explicit invocation of either must fail through the CLI rather than generate paragraph or break markup, return the input unchanged, or use a replacement formatter. This applies to output expressions, filter blocks, invocations following `safe`, invocations within supported filter chains, and invocations inside an `autoescape off` region.

For these rejected invocations, return exit status `1`, write a nonempty diagnostic to stderr, and write nothing to stdout. Empty stdout is required even when literal template text precedes the offending expression or filter block. No particular diagnostic wording is required.

## Features to Preserve
Keep all remaining original renderer obligations unchanged, including the CLI and build, JSON context mapping, variables and expressions, value formatting, supported tags, template loading and composition, remaining filters, and specified error behavior. Do not defer any additional feature.

In particular:

- HTML autoescaping remains enabled by default. In ordinary output expressions, `<`, `>`, `&`, `'`, and `"` become `&lt;`, `&gt;`, `&amp;`, `&#39;`, and `&quot;` respectively.
- `safe` and `{% autoescape off %}` continue to permit raw HTML for supported expressions. Once a value is marked safe, it remains safe through subsequent supported filters. Neither mechanism makes a retired formatter available again.
- Supported filters still compose left-to-right, and supported filter blocks continue to work.
- `striptags` continues to remove tags, including their attributes.
- `escapejs` retains its original JavaScript-escaping behavior, including uppercase hexadecimal `\uXXXX` forms, leaving `/` unchanged, and normal composition with other supported filters.
- Literal template text is emitted verbatim. Newlines, blank lines, stray percent signs, and literal braces are not normalized, converted to HTML, or rejected merely because the formatting filters have been retired.
- The original JSON type mapping and value-rendering rules remain unchanged, including lexical integer-versus-float classification, empty output for missing variables, and the specified default numeric and boolean formatting.

The retirement concerns filter invocation, not harmless occurrences of these names in literal text or data.

## API Contract
The public interface remains `/app/render <template-file>`:

- The single argument identifies a template file.
- An explicit JSON object supplied on standard input becomes the template context.
- Successful rendering returns status `0` and writes the rendered result to stdout.
- Template parsing or rendering failure returns status `1`, writes a diagnostic to stderr, and produces no stdout. Explicit use of either retired filter follows this contract, including when text precedes the failing invocation.
- A missing template-file argument or invalid JSON context retains the original status-`2` behavior.

`phone2numeric` is a supported filter under this interface and is not subject to the retirement errors. Supported templates otherwise retain their original output and error semantics.

No new contract is imposed on Go package APIs, internal filter registries, or implementation structure. This change adds no requirement for unreachable-branch handling or precedence between multiple independent errors.
