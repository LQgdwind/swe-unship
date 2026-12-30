## Task Description

Retire `background` and `font` transformation from CSS-tree’s public lexer shorthand APIs while preserving ordinary CSS parsing, syntax validation, and the remaining shorthand transformations. Callers should retain authored background and font declarations rather than reconstructing their composite values through these methods.

Keep `lexer.expandShorthand(propertyName, value)` and `lexer.compressShorthand(propertyName, longhands)` available. This is a targeted reduction in supported transformation families, not removal of the shorthand API or general CSS support for either property. Apply the same contract to the default lexer and lexers obtained through `fork()`.

## Requirement Changes

For the exact property names `background` and `font`, both shorthand methods must return actual JavaScript `null` instead of a longhand mapping or shorthand string. Retirement must not be represented by an exception or a replacement value.

The entire transformation capability for these two properties is unsupported, including CSS-wide keyword shortcuts. Supplying a CSS-wide keyword for expansion, or a complete longhand map whose values all share such a keyword for compression, must still return `null`. The background retirement applies equally to single-layer and layered declarations.

Immediate composition must also complete normally: passing the result of expansion directly into compression for either retired property must return `null`. Since retired expansion returns `null`, compression for these property names must accept that intermediate result without throwing. This guarantee applies to both default and forked lexers; it does not introduce general null-input support for retained shorthand families.

Do not add an option, feature flag, or alternate public transformer that restores the retired capabilities. Do not remove `background` or `font` from the CSS grammar, disable their ordinary matching paths, or extend the retirement to other property names or unrelated lexer functionality.

## Features to Preserve

Preserve expansion, compression, and existing equivalent-value round trips for `margin`, `padding`, `inset`, `border-radius`, `border`, `border-top`, `border-right`, `border-bottom`, `border-left`, `outline`, `list-style`, `text-decoration`, `flex-flow`, `flex`, `overflow`, and `gap`.

Box-model shorthands continue to distribute one through four values clockwise, starting at the top for sides and top-left for corners. One value supplies all four positions; two supply opposite pairs; three supply the first position, the second and fourth positions, and the third position; four supply each position separately. Compression emits the fewest values that reproduce those positions. Preserve the existing supported border-radius domain without requiring additional radius syntax.

Retained component shorthands continue to extract components independently of authored order where their syntax permits it and fill omitted components with their existing CSS initial values. Preserve these defaults in particular:

- Omitted outline or border-side width is `medium`, and omitted border-side color is `currentcolor`.
- Omitted list-style image is `none`; omitted text-decoration thickness is `auto`.
- Omitted flex-flow direction is `row`, and omitted wrapping is `nowrap`.
- Omitted flex shrink is `1` when grow and basis are supplied. Preserve CSS-initial filling rather than substituting different browser shorthand defaults.

Expansion remains one level deep. `border` produces `border-width`, `border-style`, and `border-color`, not recursively expanded side declarations. `text-decoration` retains its line, style, color, and thickness longhands; `flex` retains grow, shrink, and basis.

Component compression joins all direct longhand values with spaces in canonical order: width/style/color for borders and outlines; type/position/image for list style; line/style/color/thickness for text decoration; direction/wrap for flex flow; and grow/shrink/basis for flex.

`overflow` maps the first value to x and the second to y; `gap` maps the first to rows and the second to columns. A single value supplies both longhands. Compression reduces equal values to one value and preserves the order of unequal values.

Preserve ordinary background and font matching independently of transformation, including color-only backgrounds and supported font declarations containing weight, size, line-height, and family. Successful `matchProperty()` calls continue to expose a truthy `matched` result and `error === null`. No expansion of the existing grammar domain is required. Preserve the existing public boundaries of parsing, matching, and other lexer APIs.

Custom syntax created through `fork()` must continue to support retained transformations. In particular, adding an unrelated property definition must preserve margin expansion and compression without restoring background or font transformation.

## API Contract

`lexer.expandShorthand(propertyName, value)` accepts a CSS property-name string and a CSS value string. For retained supported shorthands, it returns an object mapping direct longhand names to primitive value strings. It returns `null` for an unrecognized shorthand, a non-shorthand property such as `color`, or a value that does not match the retained property’s syntax.

For retained families, the CSS-wide keywords `inherit`, `initial`, `unset`, `revert`, and `revert-layer` expand to every direct longhand. Preserve keyword semantics and equivalent expansion/compression round trips. Margin keyword input remains accepted with mixed capitalization and surrounding whitespace, and its expansion must contain exactly the direct margin longhands with semantically equivalent keyword strings. Compression of that returned mapping must yield a primitive string with the same keyword meaning. No particular capitalization or surrounding-whitespace serialization is required for those input variations.

`lexer.compressShorthand(propertyName, longhands)` accepts a CSS property-name string and an object mapping longhand names to strings. For retained supported shorthands, successful compression returns a primitive shorthand string. Unrecognized shorthands and incomplete required longhand sets return `null`. A complete set sharing the same lowercase CSS-wide keyword compresses to that keyword; differing CSS-wide keywords return `null` rather than concatenated text.

For `background` and `font`, the retirement result takes precedence over complete maps, otherwise valid values, and keyword shortcuts. Both methods return actual `null` on default and forked lexers, including the composed call described above.

Do not extend the accepted input types beyond these existing boundaries. No new exception class, exact error message, mapping prototype, writable-result guarantee, internal descriptor representation, or method-identity requirement is introduced.
