## Task Description

Simplify scoped ignore behavior in Obsidian Linter by retiring selective re-enabling. Explicit disable scopes should remain predictable: a bare `linter-enable` closes the most recent open scope, while an enable marker containing a rule list does not change which rules are disabled.

Apply this change to both supported comment dialects, HTML comments and Obsidian `%%` comments. Continue recognizing rule-list enable markers and protecting their lines from modification. This is a change to enable semantics, not a removal of per-rule disabling, nested scopes, or line-scoped ignores.

## Requirement Changes

A recognized `linter-enable` marker containing a rule list must be a protected no-op with respect to scope state. It must not remove disabled aliases, close or pop a scope, or introduce exceptions within a disable-all scope. This applies regardless of whether the list names one rule or several, contains repeated aliases or case variants, or refers to rules disabled by different open scopes.

The no-op must leave the entire scope stack unchanged. Consequently, later bare enables must close the same scopes, in the same last-in-first-out order, as they would if the listed enable had not occurred. Repeated listed enables must remain inert. An explicit scope left unclosed continues through end-of-file.

This change applies across rules using scoped ignores, including content transformations, heading transformations, and whitespace cleanup. A listed enable must not restore an individual transformation while its disabling scope remains open. Authors who need different enabled rules in adjacent regions can close a scope with a bare enable and open another disable scope.

Do not reject a recognized listed enable or introduce a new exception or diagnostic for it. Preserve its original marker text and surrounding whitespace, including when there is no open scope.

## Features to Preserve

Retain the existing scoped-disable and marker-recognition behavior:

- `linter-disable` without a rule list disables all rules in its scope. With a comma-separated list, it disables only the listed rule aliases; unrelated rules continue to operate.
- Disable lists remain case-insensitive, trim surrounding whitespace, remove duplicates, and ignore empty entries and trailing commas. Unknown aliases must not prevent known aliases in the same list from being disabled, and unknown-only lists must not disable unrelated known rules.
- Disable scopes may be nested and their effects accumulate. A bare `linter-enable` closes only the most recent open scope. Closing an unrelated inner scope does not release an outer scope. A bare enable with no open scope has no scoping effect. Multiple separate ignore regions in one document remain supported.
- `linter-disable-next-line` affects only the immediately following line. `linter-disable-next-n-lines: N` affects the next `N` lines. Both retain listed-rule and no-list disable-all forms and expire automatically without an explicit enable. A valid `N` is a positive base-10 integer; an invalid value has no disabling effect. These markers have no disabling effect when there is no following line, and ranges extending beyond end-of-file are clamped there.
- Markers are eligible only on standalone lines containing the marker and optional spaces or tabs. Mid-line markers and blockquote-prefixed markers must not establish scopes. Retain leading and trailing whitespace support for eligible marker lines.
- Markers inside YAML frontmatter, fenced or indented code blocks, inline code, or math blocks must not affect scoping outside those constructs. Preserve existing code-content exclusions from ordinary rule application.
- Recognized marker lines must remain unchanged by rules, even when the marker names a different rule. This protection includes line-scoped markers and the now-inert rule-list enable markers.

Outside disabled regions, preserve existing rule behavior and options. Ordinary bare URLs continue to receive angle brackets without introducing extra bracket pairs; existing exclusions for quoted URLs, inline code, and Markdown links remain intact. Trailing spaces and tabs continue to be removed by default. Preserve per-rule suppression for proper ellipsis conversion, heading-level adjustment, and trailing-whitespace cleanup without suppressing unrelated transformations.

A listed enable marker is inert without changing its text. Keep transformations before a disabled region, suppression inside it, and the behavior of later bare enable markers. Only a bare enable closes the nearest open scope; listed enables do not selectively release any rule.

## API Contract

Keep the existing public rule-application boundary available: `NoBareUrls.getRule().apply(text: string, options?: Options): string` and `TrailingSpaces.getRule().apply(text: string, options?: Options): string`, using the existing `Rule.apply` contract in `src/rules.ts`. Inputs and outputs remain Markdown strings. Omitted options or an empty options object retain existing defaults; this change adds no option or alternative return type.

For No Bare URLs, `noBareURIs` remains `false` by default, without disabling ordinary URL wrapping. For Trailing Spaces, `twoSpaceLineBreak` remains `false` by default; its enabled behavior remains unchanged. Sequential public rule application must continue to compose correctly, including URL processing followed by whitespace cleanup, with disabled content and protected marker lines preserved.

Both comment dialects retain the existing marker command spellings: `linter-disable`, `linter-enable`, `linter-disable-next-line`, and `linter-disable-next-n-lines: N`. Only explicit listed-enable scope effects are retired. Automatic expiration of line-scoped disables remains functional. No new error type, fixed error message, or broader malformed-input behavior is introduced.
