## Task Description
Update the existing **astring** ESTree-to-JavaScript generator for round two. Restore the original template-generation functionality that was deliberately deferred from round one, and retire arrow-function generation without removing support for ordinary functions or unrelated JavaScript syntax.

The starting repository is the round-one implementation, not an empty project. Keep it a functioning code generator: preserve all original requirements except the arrow capability explicitly retired below. Template generation and arrow retirement are separate changes; rejecting unsupported input does not substitute for implementing templates.

## Requirement Changes
**Restore the deferred template functionality.** Round one omitted template generation and its implementation. Round two must support `TemplateLiteral`, its `TemplateElement` quasis, and `TaggedTemplateExpression` within the original ES2022 scope.

- Surround a template literal with backticks. Emit each quasi's `value.raw` exactly, rather than substituting its cooked value, and interleave the expressions in order inside `${` and `}`.
- Handle templates without interpolations, multiple interpolations, nested templates, and nested tagged templates. Preserve raw escape sequences and raw line breaks.
- Support templates as root expressions and within otherwise supported expressions, statements, and ordinary functions. Interpolated expressions retain their normal formatting and parenthesization, including sequence expressions.
- Emit tagged templates with the tag immediately followed by the template. Apply the original parentheses-only-when-required rule: do not add grouping around an ordinary member, call, new-expression, or literal tag; group an optional-chain or lower-precedence tag when required by the grammar.
- Compose these capabilities with the arrow rejection rule. An arrow in a tag, interpolation, or deeper supported AST child must not bypass rejection.

**Retire arrow generation at the public API boundary.** For otherwise supported ESTree inputs, `generate(node)` must throw a `TypeError` if `node` is an `ArrowFunctionExpression` or an arrow occurs in an AST child position.

This applies to the whole arrow-function family: synchronous and async arrows, concise and block bodies, and identifier, default, rest, or destructured parameters. It also applies when arrows are nested in calls, objects, ordinary functions, classes, or other supported constructs. The rule is based on the AST node type, not merely on whether the arrow is a top-level expression statement.

The former arrow-rendering and arrow-specific parenthesization requirements are replaced by this rejection behavior. Do not merely change the spelling or grouping of generated arrows, and do not translate them into ordinary functions. The error message is not contractual. No particular helper, traversal strategy, dependency alias, or additional export is required.

These changes introduce no additional retired capability, option or stream contract, or restriction on effect-free private computation.

## Features to Preserve
All unretired original requirements remain active. The following boundaries are particularly important when adding templates and rejecting arrows:

- **Ordinary functions:** retain function declarations and expressions, expression-statement wrapping, ordinary-function invocation and IIFEs, and async and generator functions. Arrow rejection must not become a general ban on function syntax.
- **Objects:** retain empty and non-empty object expressions, shorthand properties, computed and quoted keys, methods, getters, and setters. An arrow-valued property is rejected because it contains an arrow; objects themselves remain supported.
- **Optional chaining and nullish coalescing:** retain optional member access, computed access, optional calls, and their composition with nullish expressions.
- **Classes:** retain the original class declaration and expression behavior, including inheritance, ordinary methods, getters, static members, fields, private names, and the originally supported static-block behavior. Non-arrow class members must remain generatable.
- **Generators and asynchronous control flow:** retain ordinary and delegated yield, async ordinary functions, and `for await...of`.
- **Other expressions and bindings:** retain arithmetic and logical operators, associativity, unary expressions, sequences, assignment expressions, calls, destructuring and rest patterns, spread arguments, and assignment arguments.
- **Statements, declarations, and modules:** retain the original control-flow, declaration, import, and export functionality. Restoring templates must not narrow these capabilities.

Preserve the original exact source formatting:

- Indentation is two spaces per level and the line terminator is `\n`. A `Program` renders top-level statements on separate lines with a trailing newline.
- A non-empty block opens with `{` on the current line, places each child on its own indented line, and closes with `}` on its own line. Empty blocks are `{}`. Non-empty object expressions likewise use one property per indented line; empty objects are `{}`. Compact illustrative notation does not override these multiline rules.
- Statements requiring terminators end in `;`; an empty statement is `;`. Binary and logical operators, assignments, and conditional operators use their original single-space formatting. Object key/value pairs use `key: value`.
- Preserve control-flow layout: parenthesized heads where applicable; `else`, `catch`, and `finally` following the preceding block's closing brace on the same line; the trailing `while` clause of a `do` statement on that same line; and `; ` separators in C-style `for` headers. Retain omitted loop clauses, `for...in`, `for...of`, optional catch bindings, labels, and labeled `break`/`continue`. Switch labels are indented one level and their consequent statements two levels.
- Preserve precedence and associativity. Add parentheses only when needed to preserve meaning or satisfy the grammar, including mixed nullish/logical operators, ambiguous `new` callees, unary-exponent combinations, and sequences in single-expression positions. Separate matching adjacent unary signs with one space rather than merging tokens or adding unnecessary parentheses. Retain expression-statement wrapping for ordinary function, class, and object expressions.
- Binding patterns remain single-line, with no spaces just inside their braces or brackets and comma-space separators. Retain shorthand bindings, renamed properties, defaults, and `...` rest syntax. Arrays retain comma-space element separation and elisions; spread remains `...expr`.
- Preserve ordinary and optional member/call syntax, computed properties, constructor arguments, generator stars attached to their keyword or method name, and `yield` versus `yield*`.
- Preserve import/export formatting: no spaces inside named-specifier braces, aliases only when the names differ, double-quoted module sources, combined default/named imports, and the original default-export rendering.
- Render ordinary literals from their values: double-quoted strings with JSON-style escaping, numbers in their default JavaScript string form, and `true`, `false`, or `null`. Preserve regular-expression pattern/flags and bigint digits followed by `n` from the corresponding AST metadata. Template raw text follows the separate rule above.

The retained scope is the original ES2022 node set, not an expansion into every possible ESTree extension. Source-map generation and comment attachment remain out of scope.

## API Contract
- Use JavaScript for **Node.js 20**, with **CommonJS** modules. Work offline; do not fetch dependencies or use third-party packages. The standard library is sufficient.
- Expose `generate` from **`/app/astring.js`**, available through `require('/app/astring.js').generate`.
- Provide an executable **`/app/setup.sh`**. The harness invokes it using `bash ./setup.sh`; it may be a no-op when no build step is needed.
- The required call is **`generate(node): string`**. For a supported arrow-free ESTree node, return its formatted JavaScript source. No options are required for the specified behavior; indentation and line endings are fixed as described above.
- Accept the original plain ESTree input shape. Positional fields `start` and `end` are removed, and ordinary `Literal` nodes have no `raw`, so render them from `value` and any relevant `regex` or `bigint` metadata. This normalization does not remove `TemplateElement.value.raw`.
- Support expression roots as well as `Program` roots. An expression root renders as an expression rather than acquiring an expression-statement semicolon or program newline. Statement and program formatting otherwise remain unchanged.
- For otherwise supported inputs containing an `ArrowFunctionExpression` at the root or in an AST child position, throw `TypeError` rather than returning generated source. This includes arrows reached through the newly restored template functionality. The exception message is unspecified.

Keep the existing public boundary and all other original observable behavior intact while implementing these two changes.
