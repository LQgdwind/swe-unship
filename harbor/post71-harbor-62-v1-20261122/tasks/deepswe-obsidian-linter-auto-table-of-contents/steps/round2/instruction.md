## Task Description

Retire configurable presentation from AutoToc in favor of one canonical Markdown format. Shared documents should receive the same TOC presentation regardless of legacy presentation settings: dash bullets, two spaces of indentation per heading level relative to `minLevel`, no generated title, and the existing default formatting in link labels.

This is a change to TOC presentation, not removal of TOC generation. Keep marker-driven generation and replacement, heading selection, protected-content handling, anchor interpretation, explicit IDs, and heading exclusions working through the existing rule application boundary. The relevant production entry point is the default export `AutoToc` in `src/rules/auto-toc.ts`.

## Requirement Changes

The following legacy options must remain accepted at the rule application boundary, but must no longer affect generated presentation:

- `listStyle`: generated entries always use dash bullets, including when callers request `number`.
- `bulletMarker`: generated entries always use `-`, including when callers supply the previously supported `*` or `+` markers.
- `orderedListStyle`: generated entries never use numeric markers or a cross-depth numeric sequence, including when callers request `increment` together with numbered presentation.
- `indentSize`: indentation is always two spaces multiplied by the difference between the heading level and `minLevel`. A heading at `minLevel` has zero indentation. Changing `minLevel` still changes the indentation baseline; a legacy indentation-width request must not override it.
- `title`: do not insert a generated title or the extra separator associated with that title, even when a nonempty title is supplied.
- `stripFormattingInToc`: retain the existing default formatted-label presentation even when this option is `true`. This does not disable formatting normalization for anchor generation.

These requirements apply together as well as individually. Legacy presentation requests must complete normally and produce a real canonical TOC, rather than disabling generation or rejecting the request. Hiding presentation controls without removing their runtime effects is insufficient. No particular metadata layout or internal helper arrangement is required.

The retirement is limited to AutoToc presentation. Do not alter unordered-list formatting elsewhere, the separate ordered-list rule, the heading-spacing rule, or shared ignore processing.

## Features to Preserve

Keep generation opt-in through `<!-- toc -->`. If no start marker is present, return the input unchanged. Recognize markers case-insensitively and retain support for extra spaces within the marker syntax. Use the first start marker and the first end marker following it. An end marker before the start marker does not close the region. If a closing marker is missing, insert `<!-- /toc -->` after the generated content and before the original text following the start marker. When multiple marker pairs exist, update only the first pair.

Replace stale content inside the selected region while preserving existing marker spelling and document content outside the replacement. Keep the existing blank-line separation between markers and generated entries and the surrounding document spacing. When no headings match the selected range, produce an empty TOC region with a blank line between its markers, not a placeholder entry.

Include only ATX headings, in document order. Exclude Setext headings and headings within the selected TOC region. Continue filtering inclusively by `minLevel` and `maxLevel`, with defaults of `2` and `6`. Allow `minLevel` to include H1 headings at zero indentation. Preserve nested structure using canonical indentation, including mixed heading depths.

At the rule boundary, continue ignoring apparent headings inside YAML frontmatter, code blocks, and math blocks. Preserve those protected contents in the returned document.

Keep existing anchor normalization separate from label presentation. For generated anchors, resolve Markdown links and wiki links to their display text, remove Markdown and wiki image embeds, and remove supported formatting markers, including bold, italic, inline code, strikethrough, and highlight. Strip trailing heading hash markers, lowercase the text, convert whitespace to hyphens, remove characters outside ASCII letters, digits, hyphens, and underscores, collapse repeated hyphens, and trim leading and trailing hyphens. Link labels retain their existing default heading-text presentation, including supported inline formatting, links, and images; trailing heading delimiters are not label content.

Deduplicate repeated base anchors within a generation in document order: the first occurrence is unsuffixed, and subsequent occurrences receive `-1`, `-2`, and so on. Maintain independent suffix sequences for different base anchors, including repetitions across heading depths.

Preserve `useExplicitIds`, defaulting to `false`. When enabled, a recognized trailing `{#id}` annotation supplies the base anchor and is omitted from the TOC label without modifying the original source heading. Repeated explicit IDs remain deduplicated. This behavior must also hold when the ignored `stripFormattingInToc` option is enabled.

Preserve `excludeHeadings`, with no exclusions by default, and its existing option normalization. Continue supporting case-insensitive literal matches and slash-delimited case-insensitive regular expressions. Exclusion removes entries from the generated TOC, not headings from the source document.

## API Contract

Keep the default export `AutoToc` from `src/rules/auto-toc.ts` usable through `AutoToc.getRule().apply(text: string, options?: Options): string`. The input is Markdown document text and an optional existing rule-options object; the return value is the complete resulting Markdown document as a string.

Preserve the existing rule wrapper, defaults, and normalization for retained options. Omitted presentation options and accepted legacy presentation options must lead to the same canonical presentation without changing retained selection or anchor semantics.

This change introduces no new exception class, fixed error message, or contract for malformed options, malformed regular expressions, invalid explicit IDs, or additional malformed-marker combinations. Internal TOC helpers and unused import aliases are not required public interfaces.
