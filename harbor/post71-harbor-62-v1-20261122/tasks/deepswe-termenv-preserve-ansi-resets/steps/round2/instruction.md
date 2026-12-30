## Task Description

Retire library-owned ANSI truncation in termenv while preserving the public compatibility entry points. Viewport layout, clipping, and wrapping policy now belong to callers. The truncation APIs must remain callable, but supported string-input calls must return their complete input unchanged rather than applying a terminal-cell budget or repairing terminal state.

Keep this change separate from ordinary style rendering. Reset-preserving rendering, Output rendering defaults, styling template helpers, tokenization, and ANSI inspection remain supported. In particular, removing truncation-time reset handling must not remove the reset reopening performed by an explicitly preservation-enabled Style.

## Requirement Changes

For every supported nonnegative width, including zero, `ansi.TruncateANSI`, `termenv.TruncateANSI`, and `Output.Truncate` return the input string byte-for-byte. The required non-Ascii template forms `Truncate(width, tail, string)` and `truncate(width, string)` have the same identity behavior through both Output function maps and standalone `TemplateFuncs`.

- Do not clip visible text, apply wide-character boundaries, or remove zero-width characters. Preserve arbitrary string bytes, including invalid UTF-8, without normalization or replacement.
- Continue accepting `Tail`, but do not reserve space for it or insert it. Empty and nonempty tails have no result effect.
- Do not append SGR resets, close open OSC 8 hyperlinks, or reopen styles after embedded resets. This applies even when the input would previously have fit within the requested width.
- Neither `TruncateOptions.PreserveResets` nor the Output preservation default changes string-input truncation results. This includes enabled defaults with zero-valued options or explicit false, and disabled defaults with explicit true.
- Preserve existing escape sequences, resets, hyperlink delimiters, and their ordering exactly. An unterminated styled string or open hyperlink remains unterminated rather than acquiring a synthesized closing sequence.

For nonnegative widths, `Style.Truncate` returns exactly the result of that Style’s `String()` method, ignoring width and truncation options. Ordinary rendering still determines its opening sequences, final rendering reset, and any rendering-side reset reopening. A truncation option alone must not enable preservation on a Style whose rendering preservation is disabled.

For plain-text input under `Ascii`, Style and Output truncation return complete plain text, with no inserted tail or ANSI. This is not a requirement to strip arbitrary escape-bearing Ascii input.

## Features to Preserve

Preserve ordinary `Style.String` and `Style.Styled` rendering, including combined style sequence ordering, foreground/background rendering, and normal final rendering resets. Unstyled rendering remains unchanged. Under `Ascii`, `Styled` remains an exact no-op on its supplied string, including existing escape bytes.

Reset reopening remains disabled by default. `Style.PreserveResets()` enables it for rendering, and `WithPreserveResets(bool)` controls the Output rendering default. `Output.String` must create styles inheriting that default; omitted and explicitly false defaults retain ordinary non-reopening behavior.

When rendering preservation is enabled, recognize `ESC[m` and any SGR sequence containing a parameter that parses to zero as resets. Preserve the original reset bytes. After a consecutive run of reset tokens, reopen the enclosing style once before subsequent non-reset content. Non-reset SGR must not itself trigger reopening. Retain the ordinary final rendering reset.

`Output.TemplateFuncs()` must propagate the Output default to every styling helper: both `Color` forms, `Foreground`, `Background`, `Bold`, `Faint`, `Italic`, `Underline`, `Overline`, `Blink`, `Reverse`, and `CrossOut`. Preserve profile-specific rendering and foreground-before-background ordering in combined color rendering. Nested styling remains subject to the same any-zero-parameter reset rule: with preservation enabled, an inner color SGR containing a zero-valued parameter can cause the enclosing style to reopen before subsequent text. Preserve existing standalone styling-template behavior across `Ascii`, `ANSI`, `ANSI256`, and `TrueColor`.

Keep public tokenization and inspection independent of the retired layout capability. Preserve token order and classification, exact control-token `Raw` bytes, and text-token `Text` bytes. Compound SGR containing a zero-valued parameter remains classified as a reset. Incomplete CSI and OSC input must retain the existing nonpanic handling boundary; this change does not introduce a broader malformed-input normalization policy.

At both package levels, preserve stripping, visible-width measurement, and ANSI detection for recognized SGR and OSC 8 controls. These controls do not contribute visible width; wide runes occupy two cells and U+200B occupies zero. Plain text remains distinguishable from recognized ANSI-bearing text. Inspection must continue to work on complete strings returned by the compatibility truncation APIs.

Keep existing profile, color conversion, rendering, template, environment, terminal-output, and screen-control APIs outside this change at their existing semantic boundaries.

## API Contract

Retain these string-returning compatibility interfaces:

- `ansi.TruncateANSI(string, int, ansi.TruncateOptions) string`
- `termenv.TruncateANSI(string, int, termenv.TruncateOptions) string`
- `(termenv.Output).Truncate(string, int, termenv.TruncateOptions) string`
- `(termenv.Style).Truncate(int, termenv.TruncateOptions) string`

Both `TruncateOptions` types retain `Tail string` and `PreserveResets bool`. Supported nonnegative-width calls remain successful and return the identity or ordinary-rendering result specified above. Preserve callable non-Ascii template helpers with argument order `Truncate(width, tail, string)` and `truncate(width, string)`.

Retain `Style.PreserveResets() Style`, `WithPreserveResets(bool) OutputOption`, `Output.String`, `Output.TemplateFuncs()`, and standalone `TemplateFuncs(Profile)` with their retained rendering semantics.

The `ansi` package continues exporting `TokenType`, the named constants `TokenText`, `TokenSGR`, `TokenReset`, `TokenHyperlinkOpen`, and `TokenHyperlinkClose`, and `Tokenize(string) []Token`. `Token` retains exported fields `Type TokenType`, `Raw string`, and `Text string`. No concrete numeric enum representation is required. Beyond the retained payload boundaries above, no additional text-token `Raw` or control-token `Text` value convention is prescribed.

Both `ansi` and `termenv` retain `StripANSI(string) string`, `ANSIWidth(string) int`, and `HasANSI(string) bool`.

This task adds no contract for negative widths, invalid argument types or arities, exact diagnostic messages, optional uppercase helper arity, or Ascii truncation-helper registration. It does not require additional options-bearing standalone template APIs, particular internal delegation, storage, or source layout, nor expand inspection to unrelated control-sequence families.
