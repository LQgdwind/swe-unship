## Task Description
Update the `sec_parser` library, which converts SEC EDGAR 10-Q and 10-K filing HTML into ordered semantic elements and document trees. Restore caller-replaceable tree-nesting rules, which were omitted from the preceding stage, while retiring the separate ability to supply a processing pipeline to the public filing-parser constructors.

These changes have different boundaries: tree construction must support caller-defined nesting, but filing parsers must use their existing controlled classification pipeline. Default parsing and default tree construction must continue to work. Do not introduce a replacement parser pipeline-injection API or change unrelated element, serialization, rendering, or classification behavior.

The environment is offline. Use the installed dependencies without fetching or installing additional packages.

## Requirement Changes
Restore `TreeBuilder(get_rules=...).build(elements)`. The `get_rules` argument is a zero-argument callable returning a list of `AbstractNestingRule` instances. Its rules replace the default rules rather than supplementing them. A supplied callable must be used even when its boolean value is false.

Custom rules must control the resulting hierarchy:

- A prospective parent is eligible when any supplied rule accepts the parent/child pair. A rejecting rule must not override another rule's acceptance.
- Rules may accept all pairs, reject all pairs, or select parents and children independently. An empty rule list permits no nesting; it must not restore default parenting.
- Prefer the nearest eligible preceding parent in the current hierarchy. Rejection of a nearer candidate must still allow an eligible earlier parent. If no candidate qualifies, the element becomes a root.
- Preserve input order among roots and siblings and retain the original semantic-element objects in tree nodes. Custom rules must be able to produce a descending branch from elements that default rules would leave as siblings.

Separately, retire caller-supplied processing pipelines from the public `Edgar10QParser` and `Edgar10KParser` constructors. An explicitly supplied, non-None `get_steps` callable must raise the built-in `TypeError` during construction, whether passed positionally or by keyword. Reject it without invoking it or executing a processing step; no parser instance is returned.

This rejection must not depend on callable truthiness, callable form, or proposed pipeline contents. Functions, bound methods, fully bound `functools.partial` objects, and callable instances are covered, including falsey callable objects. A factory proposing an empty pipeline is rejected just like one proposing valid standalone steps or an ordered transformation pipeline. Callers can no longer use this capability to bypass classification, suppress merging or furniture detection, or substitute custom output elements.

Construction without `get_steps` remains supported. Behavior for explicitly supplied `get_steps=None`, an exact reflected constructor signature, and the rejection message are not prescribed. This change does not require retaining unused internal aliases or implementation symbols.

## Features to Preserve
Preserve default parsing behavior and document ordering for both filing types:

- Retain emphasis recognition and heading-level assignment. Bold includes the keyword and numeric weights of at least 600; weaker weights do not qualify as bold. Italic, centered, underlined, and overwhelmingly uppercase headings retain recognition. A small emphasized fragment must not promote an ordinary paragraph. Levels start at zero, follow the first appearance of distinct emphasis styles, and reuse a repeated style's level; font size and color alone do not distinguish styles.
- Retain adjacent body-text merging, with headings separating body runs; recurring page-number and running-header detection; and introductory-matter handling. Preserve supplementary-text precedence over recurring furniture, furniture precedence over ordinary emphasis, and standard-section precedence over emphasis. Matter before the first standard Part remains introductory where applicable.
- Preserve the existing quarterly and annual section schemes, Part and Item levels, Part-scoped identifiers, and document-order acceptance of sections. An already-passed section must not be promoted again when it reappears out of order. Whole-filing classification must continue to compose correctly across supplementary notes, tables, headings, and mixed-content containers.
- Preserve multi-row table classification, single-row fallthrough, table-of-contents recognition, empty-element classification, standalone images, and image-plus-text separation. Nested wrappers, inline emphasis, and entities retain their existing text and classification behavior.

Output options remain unchanged. Irrelevant elements are excluded by default. Containers are recursively flattened by default in document order. With `include_containers=True`, a container appears immediately before its expanded contents, including nested containers. With `unwrap_elements=False`, containers remain whole instead of exposing their contents separately. `include_irrelevant_elements=True` retains irrelevant elements.

Keep existing element text, serialization, preview, table Markdown, table-summary, and tree-rendering APIs, including field names, optional-content boundaries, row-count reporting, plain rendering, and ignored-type filtering. Invalid `HtmlTag` input raises `TypeError`; negative title levels and composite construction without inner elements raise `SecParserValueError`.

Default trees retain section/title hierarchy and title-level nesting, including equal-ranked titles remaining siblings. Keep root iteration and consistent node reparenting: adding a child to a new parent detaches it from its former parent. Standalone processing steps remain supported independently of parser construction.

## API Contract
`sec_parser` remains the public package boundary. Both parser classes retain `parse(html, *, unwrap_elements=None, include_containers=None, include_irrelevant_elements=None)`, accepting filing HTML strings and returning an ordered list of semantic elements with the existing output-option semantics.

`TreeBuilder().build(elements)` continues to use the default rules and returns a `SemanticTree`. `TreeBuilder(get_rules=factory).build(elements)` returns the same public tree type using the replacement rules described above. `AbstractNestingRule` remains available for subclassing through `_should_be_nested_under(self, parent, child)`, whose boolean result determines whether that rule accepts the semantic-element pair. Tree customization is independent of, and must not be rejected as, parser pipeline injection.

`AbstractProcessingStep` remains importable directly from `sec_parser`. Subclasses implement `_process(self, elements)`; callers invoke `process(elements)`. The first call executes the standalone transformation and returns its resulting element list. A second call on the same instance raises `SecParserRuntimeError`. Public elements remain constructible from `HtmlTag` wrappers around BeautifulSoup tags, and their read-only `html_tag` property remains available for constructing replacement elements with preserved text. None of these standalone operations depends on parser pipeline injection.
