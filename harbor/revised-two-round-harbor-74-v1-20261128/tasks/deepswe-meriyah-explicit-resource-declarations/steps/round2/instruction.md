## Task Description

Update Meriyah’s explicit resource-management grammar in two complementary ways: implement the synchronous resource-loop functionality deferred from the first round, and retire asynchronous resource declarations. The consuming toolchain retains synchronous resource management but no longer supports asynchronous-disposal lowering, so the parser must reject asynchronous resource declarations rather than silently accept syntax the toolchain cannot implement.

Keep this change focused on the existing parsing boundary. Asynchronous iteration, ordinary await expressions, synchronous resource declarations, and contextual uses of the identifier `using` remain distinct from the asynchronous-disposal syntax being removed. Existing diagnostics for malformed resource declarations must remain meaningful, including diagnostics for malformed asynchronous forms.

## Requirement Changes

Implement the deferred original requirement for synchronous `using` declarations in loop heads. With `next: true`, both ordinary for-of and for-await-of loops must support synchronous resource bindings. This functionality was omitted from the first-round implementation and is an explicit duty in this round, not functionality to assume is already present.

Ordinary for-of resource heads must work in scripts and modules, including script top level and nested scopes. For-await-of resource heads must work wherever asynchronous iteration is already permitted, including async functions and module top level. Preserve valid contextual binding identifiers, including `of`, and the distinction between an ordinary for-of loop and asynchronous iteration. Support the existing iterable-expression semantics, including awaited iterable acquisition where the surrounding context permits it.

A synchronous resource-loop head produces a `VariableDeclaration` with `kind: 'using'`, containing one identifier binding whose initializer is `null`. It is the `left` of a `ForOfStatement`; the loop’s `await` property distinguishes ordinary and asynchronous iteration. Preserve the iterable expression, loop body, and surrounding statements in the resulting AST.

Separately, with `next: true`, retire successful parsing of these previously valid asynchronous resource forms:

- `await using` declaration statements at module top level and within async functions, async arrows, async methods, and async generators, including declarations with multiple declarators.
- `await using` declarations in ordinary for-of and for-await-of heads, both at module top level and within valid async contexts.

These retired forms must raise `SyntaxError` instead of returning a successful AST containing the asynchronous resource declaration. No particular new diagnostic wording is required for formerly valid forms. This retirement does not remove asynchronous iteration or synchronous `using` declarations within for-await-of loops, and it does not replace the existing diagnostics for malformed resource declarations.

## Features to Preserve

Retain synchronous `using` declaration statements with `next: true`. Preserve single and multiple declarators, their identifiers and initializers, and the `VariableDeclaration` AST shape with `kind: 'using'`. Initializers retain their ordinary expression structure, including calls, property access, computed access, construction, conditional expressions, and await expressions in permitted contexts. Awaiting resource acquisition does not turn a synchronous declaration into an asynchronous-disposal declaration.

Preserve synchronous declarations at module top level and in their existing supported nested scopes: functions, blocks, control-flow bodies, switch cases, class constructors, and class static blocks. Multiple declarations and neighboring statements must remain intact. Continue rejecting a synchronous declaration statement at script global scope; this restriction does not prohibit the newly required synchronous for-of resource heads at script top level.

Keep `using` contextual rather than making it universally reserved. When `next` is disabled, retain its ordinary identifier behavior. With `next` enabled, preserve identifier uses that are not resource declarations, including assignments, calls, member access, binary and conditional expressions, updates, and labels. Existing identifier uses in variable, function, class, and property names remain unchanged within their established grammar boundaries.

A resource declaration requires no LineTerminator between `using` and its binding identifier. A line break, including one inside a comment, must retain identifier disambiguation rather than force a resource declaration.

Preserve ordinary loop-head expression parsing with `next` enabled or disabled. Identifier, assignment, call, and member-expression heads involving `using` must retain their corresponding AST nodes rather than disappear into an empty initializer. Ordinary for-in iteration over the identifier `using` remains distinct from a prohibited resource declaration in a for-in head. Likewise, ordinary await expressions whose operand is the identifier `using`, or a call or member expression based on it, remain supported in valid contexts and retain their operand AST.

## API Contract

Keep the existing exported `parseSource(source: string, rawOptions?: Options, context?: Context): ESTree.Program` boundary in `src/parser.ts` callable with its existing options and return conventions. Successful parsing returns the normal program AST. The feature changes apply through the existing `next` option and script/module context handling; they do not introduce a replacement parser API.

The newly required synchronous resource-loop declarations use the same declaration and declarator representation as retained synchronous resource statements, with the loop-specific single binding and absent initializer described above. Do not broaden script or async-context permissions to implement them.

Preserve these diagnostic boundaries and required message substrings:

- A synchronous declaration statement at script global scope reports `not allowed in the global scope`.
- An `await using` declaration statement outside an async context or module top level reports `only allowed inside async`. Module parsing does not make a nested synchronous function or arrow asynchronous. Invalid asynchronous loop heads retain their existing async-context rejection.
- A resource declaration statement with a missing initializer reports `must have an initializer`, including when only some declarators have initializers.
- Resource declarations in for-in heads report `not allowed in for-in`, for both resource kinds, with or without an initializer. Preserve this diagnostic in script and module contexts and in outer for-await loops where their context permits parsing the head.
- Object and array destructuring in resource declarations report `cannot have destructuring`.

At script top level, an `await using` declaration statement must report the async-context diagnostic rather than the script-global diagnostic. Retiring formerly valid asynchronous declarations must not obscure these retained malformed-input diagnostics.
