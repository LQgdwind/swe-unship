## Task Description

Update the Go `minify` CLI in two independent ways: preserve the author's CSS color representation, and implement the original XML whitespace-retention option deferred from round one. Stable named, hexadecimal, and functional color notation supports stylesheet review and source-diff tooling. Retire semantic color shortening without disabling CSS processing or unrelated minification.

Round one intentionally omitted `--xml-keep-whitespace` and its implementation while retaining default XML minification. This round must implement that deferred functionality. It is separate from the CSS behavior being removed.

Keep the existing command-line and build interfaces. Do not introduce a CSS mode flag or require a new library API. Existing supported color inputs must remain successful inputs.

## Requirement Changes

Replace shortest-equivalent color selection with representation stability for the existing supported color forms:

- Preserve hexadecimal notation and its digit count. Do not compress repeated pairs in six- or eight-digit colors into three- or four-digit colors.
- Keep named colors as named colors rather than converting them to hexadecimal notation.
- Keep hexadecimal colors as hexadecimal colors rather than replacing them with color names.
- Preserve RGB functional notation rather than interpreting channels to select a hexadecimal color or name. This applies to the existing comma-separated and space-separated RGB syntax.
- Preserve HSL functional notation rather than converting it to another color representation.
- Retain an explicitly supplied fully opaque alpha channel instead of dropping it, including in hexadecimal and supported functional notation.
- Retain zero-alpha RGBA notation instead of replacing it with `transparent`.

Hexadecimal digit lowercasing remains enabled: it is lexical normalization, not representation conversion. Already-minified supported functional color spellings must remain unchanged by the retired optimization. Keep the existing partial-alpha HSLA preservation boundary; this task does not expand support to undocumented alpha syntaxes or color functions.

Representation stability does not mean preserving redundant lexical bytes. Continue ordinary comment removal, comma whitespace removal, and whitespace-run collapse inside RGB/RGBA and HSL/HSLA functions, including supported partial-alpha forms. Preserve required separators in space-separated notation. Do not reject supported color inputs as a substitute for preserving their representations, and do not restore semantic color conversion under another option.

Implement the deferred `--xml-keep-whitespace` option for `--type=xml`:

- Retain whitespace-only text nodes and leading and trailing text-space boundaries while collapsing whitespace runs to a single space.
- Retain these boundaries inside elements, around child elements and processing instructions, between siblings, and at document boundaries.
- Preserve whitespace-only element content rather than treating the element as empty.
- Continue applying the other XML rules, including comment removal, CDATA unwrapping with necessary escaping, and self-closing only elements already empty in the source.
- Without the option, retain the existing default XML minification behavior.

The XML addition does not extend the CSS deletion scope or retire any XML functionality.

## Features to Preserve

Preserve the existing non-color behavior of CSS, JSON, and XML processing within their supported boundaries.

For CSS:

- Continue removing redundant selector, combinator, declaration, punctuation, and inter-rule whitespace. Collapse ordinary value whitespace while retaining required separators. Remove trailing declaration semicolons, empty declarations, and empty rules.
- Remove ordinary comments, including comments between selector tokens; preserve and trim bang comments. Lowercase element selectors and at-rule keywords, but preserve case-sensitive class names, ID selectors, and custom identifiers. A hash in an ID selector must not be treated as a hexadecimal color.
- Preserve string contents and case-sensitive URL payloads. Color-looking text inside a string or URL is not a color token and must not be lowercased or otherwise transformed as one. Retain safe URL unquoting and its existing validity boundary.
- Continue safely unquoting identifier-valued attribute selectors across the supported operators. Values that are not valid unquoted identifiers must retain quotes.
- Retain numeric normalization outside the removed color conversions: remove redundant fractional zeros, simplify integral values and signed zero, omit the leading integer zero in CSS fractions, and use scientific notation under the existing shortening rules. Preserve negative nonzero lengths. Remove units from zero lengths and angles while retaining percentage units where required. Keep significant-digit precision control.
- Retain mirrorable box-shorthand reduction, including when followed by `!important`; do not collapse asymmetric shorthands. Preserve font-weight keyword normalization. Remove annotation whitespace while preserving the letter case of the `important` keyword.
- Preserve supported `calc()` bodies and nested expression spacing, `min()` expressions, `var()` references, keyframes, and custom-property handling. Keep existing trimming around custom-property values and whitespace removal after a `var()` fallback comma.
- Preserve media-list structure, negation and qualification keywords, and feature-query whitespace minification. A media query beginning with a parenthesis does not need a separating space after its keyword; keyword-led queries retain that separator. Keep existing `@supports`, `@import`, and `@charset` handling.
- Keep empty-input success and existing lenient recovery for supported malformed CSS; do not introduce strict validation as part of this change.

For JSON, continue removing insignificant whitespace while preserving nesting, literals, object-key order, duplicate keys, string contents, and escape spellings. Retain numeric canonicalization, significant-digit precision, required leading zeros on fractions, signed-zero simplification, and existing handling of extreme exponents. Scientific notation remains subject to the existing strict-shortening decision; ties retain the plain form. `--json-keep-numbers` preserves original numeric literals. Invalid JSON remains an error with a diagnostic on stderr, while empty input succeeds with empty output.

For XML, retain default text-whitespace collapse and trimming of insignificant whitespace, comment removal, attribute-assignment normalization, single-space attribute separation, and supported quote preservation. Keep self-closing behavior for elements already empty in the source. An element made empty solely by removing comments or whitespace must retain its explicit opening and closing tags.

Preserve XML declarations, processing instructions, and character entity references. Always unwrap CDATA to text, preserving its text spacing and escaping characters when necessary. Emitted character data must remain valid when unwrapped sections, ordinary text, or text separated by removed comments become adjacent: prevent a forbidden `]]>` sequence from appearing in character data. Ordinary greater-than characters remain unescaped when safe. The restored whitespace option changes whitespace retention, not these other XML rules.

## API Contract

The build must continue producing `/app/minify` through the existing `setup.sh` interface. Retain the original Go language and dependency constraints.

The CLI reads a document from stdin. `--type=<css|json|xml>` selects the corresponding supported processor. Reading stdin without a type remains an error: exit nonzero and emit a diagnostic on stderr.

By default, write the exact minified document to stdout with no appended newline. Preserve `-o <file>` and `--output <file>` for writing the result to a named file instead of stdout. Empty input produces empty output with exit code `0`.

Supported color-preserving CSS operations and supported XML operations using the restored option must succeed with process exit code `0`. No new error category or diagnostic is introduced by the color change. Whitespace retained by the XML option is document output, not an automatically appended newline.

Keep `--css-precision <n>` for significant-digit rounding of CSS numbers outside the removed color conversions and `--json-precision <n>` for JSON numbers. Their default value is `0`, meaning no precision limit. Keep `--json-keep-numbers` as an opt-in option, and restore `--xml-keep-whitespace` with the behavior specified above.

These requirements concern observable CLI behavior. They do not mandate particular internal helpers, import aliases, or source organization. Keep unrelated processing and existing interfaces available without expanding their supported-input boundaries.
