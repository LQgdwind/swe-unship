## Task Description

Retire document-history restoration through the canvas rich-text editor’s public undo and redo commands. The embedding application now owns authoritative document history, and restoring editor-local snapshots can overwrite its latest document state.

Keep `editor.command.executeUndo()` and `editor.command.executeRedo()` available as compatibility entry points. They must silently preserve the latest successfully edited document, with that state observable immediately after invocation without awaiting a result. Do not remove the commands, throw unsupported-operation exceptions, or disable editing to avoid restoring its results.

This is a narrowly scoped change to the existing TypeScript canvas-editor library. Its existing public editing, document-model, and serialization contracts remain binding except for document restoration through these two commands.

## Requirement Changes

Neither compatibility command may navigate editor-local document history or initiate restoration of earlier document data, whether immediately or deferred until after returning.

After supported editing operations, each command must complete without throwing and leave normalized `getValue().data` equal to the latest successfully edited state. This applies to multi-element insertion in one command, replacement of a non-empty selection, selected-text bold formatting, table insertion, explicit unordered-list restyling, and clearing a heading together with its derived formatting.

Repeated calls must remain non-throwing and preserve the latest document data, including consecutive undo calls, consecutive redo calls, and alternating calls. Ordinary editing must continue to work after either command and when further edits are interleaved with compatibility calls. A later compatibility call must preserve those further edits as well.

Whole-document replacement through `executeSetValue` remains an observable history boundary: subsequent undo and redo calls preserve the replacement and must not resurrect the preceding document.

Only document restoration through these two public commands is retired. This task does not require an external history implementation or embedding-application changes. It introduces no requirement concerning internal snapshot storage, history allocation, helper names, cursor movement caused by the compatibility commands, rendering counts, event delivery, their return values, or invalid-input handling.

## Features to Preserve

Preserve the existing editing and reading APIs rather than narrowing them to the workflows listed above. In particular:

- Ordinary insertion retains document order and normalized adjacent text. Inserting into a non-empty half-open selection replaces its content while preserving surrounding text and paragraph breaks. Retain existing grapheme-based selection, range round-tripping, and active-zone isolation without imposing an additional normalization inventory.
- Selected-text bold editing retains normalization and selection-wide toggling: if any selected character is not bold, the entire selection becomes bold; if all are bold, the entire selection is cleared. Toggling does not change the text. Bold at an ordinary collapsed text caret leaves the existing document model unchanged; this does not add a future-typing-default guarantee. Preserve existing underline, color-setting and color-clearing behavior, and character-format clearing that leaves paragraph alignment intact.
- HTML export preserves document text and expresses bold formatting through meaningful inline CSS. No particular CSS spelling or fixed numeric font weight is required; normal text rendering or stylesheet-only bold is not a substitute for inline bold styling.
- Explicit unordered-list restyling retains the list and its content. Reapplying the same explicit list type and style removes the list cleanly. Ordered-list markers remain one-based and increment for every actual item, including retained empty items. Heading application preserves heading content, level, derived bold formatting and finite numeric size, while keeping the leading empty paragraph separate. Clearing a heading removes its structural title and active level, bold and size formatting. Optional unset fields may be absent or carry inactive values; no exact heading size is introduced.
- Empty table insertion retains requested dimensions, unit cell spans and normalized empty cell content. Preserve existing cell targeting, rectangular merge and cancel-merge, horizontal splits, row and column insertion, deletion, and text serialization. Vertical splits add a column, retain the target’s content, and place a new empty single-column cell immediately to its right. Existing content remains in order, and every row covers the resulting grid without gaps, overlaps or out-of-bounds spans. Non-target rows are not required to use a particular cell-count or sibling-span representation. Preserve these operations on empty tables and the supported populated vertical-split and top-row-placement workflows. Top-row insertion places the empty row before existing content, not merely anywhere that produces the same dimensions.
- Search remains literal by default, including keywords containing regular-expression syntax, and literal lookup remains available with no active search. Explicit `isRegEnable: true` enables regular-expression matching; `isIgnoreCase` defaults to `true`. Match ranges retain correct positions and actual matched lengths using a consistent coordinate convention, independently of getter-array order. Indexed replacement remains zero-based and document ordered. Retain existing replacement formatting inheritance, length-changing replace-all, deletion, multilingual matching, and wrapping navigation with one-based active indices.

Preserve existing form-control lookup and normalized content, hyperlinks, separators, page breaks, and the remaining public library behavior. These unchanged APIs retain their existing semantic boundaries; this change does not introduce new independent capabilities.

## API Contract

The library entry remains `src/editor/index.ts`, default-exporting `Editor` and retaining the original public enum exports and contractual string values. Preserve `new Editor(container, data, options?)`, `editor.command`, the document model, and existing focus, selection, editing, structural, zone and reading signatures. The library remains TypeScript with no external runtime dependencies beyond browser DOM and Canvas APIs.

`executeUndo()` and `executeRedo()` take no arguments. Ordinary invocation must not throw. Their required document-state result is preservation of the latest normalized document data immediately after the call, without awaiting completion, and no deferred restoration initiated by the call. This timing requirement does not prescribe a JavaScript return type. Document-state equality concerns normalized data, not object identity or informational version metadata.

`getValue()` retains its normalized document result and informational version boundary. `getText()` and `getHTML()` retain their per-zone string results and existing serialization semantics. `executeSetValue` retains document replacement behavior and the non-resurrection boundary described above.

No additional lookup API, configuration default, error type, private identifier, CSS spelling, or internal history representation is required. All existing public obligations not expressly superseded by this history-command retirement remain in force.
