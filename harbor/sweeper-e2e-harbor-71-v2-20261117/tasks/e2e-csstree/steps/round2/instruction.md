## Task Description

Simplify the public AST traversal API of `stylesheet-tree` to a single function-handler interface. The package-level named export `walk`, exposed through `src/index.js`, must continue to support ordinary preorder traversal and tree transformation, but must no longer accept visitor options objects.

This is an intentional API retirement: configurable object visitors are being removed, not repaired or replaced with another visitor configuration format. Preserve parsing, generation, searching, explicit List mutations, and the adjacent AST utility workflows. In particular, reverse searching must remain available through `findLast` even though reverse visitors are no longer supported by the public `walk` entry point.

## Requirement Changes

Keep `walk(ast, handler)` exported and callable with a function. When its second argument is a visitor options object, synchronously throw an `Error` with the exact message:

`walk() options objects are no longer supported; pass a function`

Reject the object before invoking any visitor callback. This applies to objects containing entry or exit callbacks, combined entry and exit callbacks, filtering or direction options, and callbacks intended to prune or terminate traversal. An empty options object must receive the same error. Do not silently ignore options, partially traverse the tree, or execute a callback before rejecting the call.

Object-based postorder visitation, type-filtered visitation, and reverse visitation are no longer public `walk` capabilities. Removing the object interface does not remove pruning or termination from function handlers.

The changed boundary is specifically the package-level named export. Do not extend this retirement to factory-produced toolkit APIs, `definitionSyntax.walk`, or private traversal machinery merely because they share related concepts or helpers. Missing arguments, primitive non-function arguments, `null`, and other undocumented input forms receive no new error guarantee from this task.

## Features to Preserve

Function handlers must continue to visit the root and its descendants in natural document order, visiting each node before its children. Preserve the existing natural ordering of node fields and List siblings, including traversal of rule selector structures before their blocks and declaration values after their declarations.

Preserve function-handler control flow through both context and exported tokens:

- Returning `this.skip` or `walk.skip` visits the current node but prevents traversal of its entire subtree. Skipping a block must exclude its declarations and their value descendants without terminating the rest of the walk.
- Returning `this.break` or `walk.break` stops the whole traversal immediately. No descendants or later siblings may receive callbacks after the terminating node.

Preserve the declaration-context distinction exposed through the handler’s `this`: a URL inside an import prelude has `this.declaration === null`, while a URL inside a declaration value has a non-null declaration context. This task does not introduce additional guarantees for other context fields.

Handlers must retain the node, item, and containing-list arguments needed for transformation. Removing a declaration with `list.remove(item)` during traversal must remain supported across multiple rules; subsequent generation must reflect the deletions while preserving unrelated declarations and rules.

Keep `find`, `findLast`, and `findAll` working independently of the visitor retirement. They must retain first-natural-match, first-reverse-match, and all-natural-matches semantics, respectively. Reverse search must not fail merely because traversal internals previously used an options object.

Preserve deep clone independence: changing selector nodes in a cloned AST through function-handler traversal must affect only the copy. Preserve recursive conversion between List-backed and array-backed children, including root and nested block children, without losing declaration content or changing the CSS represented by a conversion round trip.

Other existing public capabilities remain unchanged, including CSS parsing and generation, source-map generation, selector and value AST structures, at-rule handling, tokenization, List queries and mutations, lexer validation and grammar extension, definition-syntax utilities, name analysis, and identifier, string, and URL codecs. The visitor retirement must not alter their existing API boundaries.

## API Contract

- `walk(ast, handler)` accepts an existing supported AST and a function called as `handler(node, item, list)`. For List members, `item` is the node’s wrapper and `list` is its containing List; these arguments are absent for nodes outside a List. Function traversal retains its existing `undefined` return value.
- `walk.skip` and `walk.break` remain available on the public function, with corresponding control tokens on the handler context. Their pruning and termination semantics apply to function handlers.
- `walk(ast, optionsObject)` throws the specified synchronous `Error` and invokes neither entry nor exit callbacks. There is no supported object-visitor compatibility path.
- `find(ast, fn)` returns the first node satisfying the predicate in natural order; `findLast(ast, fn)` returns the first satisfying node in reverse order. `findAll(ast, fn)` returns an array of matching nodes in natural order. Retain their existing predicate calling convention and unmatched-result behavior.
- `clone(ast)` returns a deep, independent AST copy. `toPlainObject(ast)` recursively converts List children to arrays; `fromPlainObject(object)` recursively converts children arrays to List instances and returns the tree. Preserve node content and generation compatibility throughout these workflows.

No particular internal traversal architecture, helper identity, or import alias is part of this change’s contract.
