## Task Description

Replace ripgrep’s application-specific `grep+` hyperlink shorthand with a built-in `file-local` alias for hostname-free file URLs. Apply the replacement consistently across public hyperlink parsing, command-line argument processing, the public alias catalog, diagnostics, rendered help, and generated zsh completion.

This is a narrowly scoped catalog change, not a restriction on custom URL schemes. Preserve the remaining aliases, explicit-format expressiveness, printer capability checks, and existing platform-specific path conversion.

## Requirement Changes

Retire only the built-in alias named `grep+`. Parsing the bare name through `HyperlinkFormat` must return `HyperlinkFormatError` through the existing invalid-format path for nonempty formats without variables. The CLI must reject `--hyperlink-format=grep+`, exit with status 2, report the existing invalid hyperlink-format diagnostic, and emit no search-result OSC hyperlink.

Remove `grep+` from the public catalog, valid-alias recommendations, the `--hyperlink-format` long-help alias list, and described zsh hyperlink-alias suggestions. The explicit template `grep+://{path}:{line}` remains valid and must display unchanged; the URL scheme itself is not forbidden.

Preserve these adjacent behaviors:

- Keep `default`, `none`, `file`, `kitty`, `macvim`, `textmate`, `vscode`, `vscode-insiders`, and `vscodium`, with their existing expansions and descriptive metadata. The `default` alias remains `file://{path}` on Windows and `file://{host}{path}` elsewhere. The `file` alias continues to include the hostname.
- Keep the public catalog lexicographically sorted. When stable display-priority sorting is applied, `default` comes first, `none` second, and ordinary aliases follow in lexical order. Ordinary aliases have `None` priority; particular numeric priority values are not contractual. This does not require every catalog consumer to apply priority sorting.
- Preserve explicit custom-template parsing and display, including `file://{path}` and `file://{host}{path}#{line}`, through both public parsing and CLI argument processing. Nonempty variable-free formats remain invalid.
- Preserve existing empty-format handling, scheme validation, brace escaping, unknown-variable rejection, required-path validation, and the requirement that a format using `column` also contain `line`.
- Leave path conversion outside the alias replacement. Preserve Unix absolute-path conversion and existing percent encoding, including `%20` for spaces. On Windows, retain filesystem-free absolute-path conversion, ordinary parent-component normalization, and existing support for local, UNC, verbatim-local, and verbatim-UNC paths. Do not introduce new normalization semantics.

Keep rendered help and completion generation tied to the current alias definitions rather than substituting independent hardcoded lists. Preserve the existing hyperlink-variable completion interface and its semantic boundary: required `path`, hostname `host`, match-coordinate `line` and `column`, the dependency of `column` on `line`, and the WSL-prefix purpose of `wslprefix`. No new descriptive wording is required for these unchanged suggestions.

## New Requirements

Add `file-local` as a built-in alias resolving exactly to `file://{path}`. Public parsing must accept its bare name, and displaying the resulting `HyperlinkFormat` must yield the explicit template.

Expose exactly one `file-local` catalog entry in its normal lexical position. Give it a concise, nonempty description identifying `file://` URLs without hostname interpolation. Its `display_priority()` must return `None`. Repeated catalog retrieval must provide consistent names and descriptions.

Include the alias in valid-alias diagnostic recommendations, rendered long help, and described zsh hyperlink-alias suggestions. The help alias list must correspond to the current catalog without extra or duplicate aliases and retain its existing display-priority ordering. Generated zsh alias suggestions must correspond to the catalog names and descriptions without extra or duplicate entries, retaining the generator’s lexical catalog order.

The new alias must work through public printer configuration and CLI searches. With color-enabled, hyperlink-capable output, it must produce the same output as the explicit `file://{path}` template. On Unix, its OSC target is `file://` followed by the existing encoded absolute path. A configured hostname must not be interpolated into that target. Paths containing spaces must retain the existing percent encoding, and selecting the alias must not change matching text. A matching search using `--hyperlink-format=file-local` must succeed under the existing search-status semantics.

## API Contract

Keep `HyperlinkFormat`’s public `FromStr` and `Display` implementations. Parsing returns `Result<HyperlinkFormat, HyperlinkFormatError>`; successful alias parsing displays the expanded template. Preserve `HyperlinkFormat::empty()`, the empty default format, `is_empty()`, and configuration through `into_config` and `HyperlinkEnvironment`. An empty format remains valid and disables hyperlinks. No new parser entry point is required.

Keep `hyperlink_aliases() -> Vec<HyperlinkAlias>` and the public `name()`, `description()`, and `display_priority()` accessors. Catalog retrieval remains available even though the retired entry is absent. For nonempty variable-free invalid formats, the existing error’s valid-alias recommendations must omit `grep+` and include `file-local`, retaining catalog-derived priority ordering without unrelated diagnostic changes.

Retain the custom-format variables `path`, `host`, `line`, `column`, and `wslprefix`. Preserve existing hostname, encoded-path, and actual match-line and match-column interpolation through the public printer and searcher interfaces, including coordinates other than their defaults. Missing line or column values continue to interpolate as 1. Existing scheme and brace validation boundaries remain unchanged.

The `none` alias must suppress OSC hyperlinks. Writers reporting no hyperlink support or, independently, no color support must receive no hyperlink operations; ordinary matching text must remain available.

Rendered `--help` and `rg --generate=complete-zsh` must continue to succeed. Outside the specified shorthand retirement and new alias, retain existing search, filtering, matching, configuration, and output behavior.
