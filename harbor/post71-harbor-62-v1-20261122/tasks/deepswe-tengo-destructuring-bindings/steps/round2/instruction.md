## Task Description

Retire destructuring function parameters from Tengo while retaining destructuring declarations. This change simplifies function signatures for documentation and tooling without removing the ability to accept arrays or maps through named identifier parameters and destructure those values with `:=` inside the function body.

The change concerns source acceptance through the public compilation API. Any array or map binding pattern in a function parameter list must cause compilation to fail before execution. Keep the existing declaration semantics, ordinary function behavior, and array/map literal syntax intact.

## Requirement Changes

Reject array and map binding patterns in every function parameter position. This applies both to signatures made entirely of patterns and to patterns mixed with ordinary identifier parameters, whether a pattern appears before or after an identifier. Nested patterns, defaults, rest elements within array patterns, and empty patterns are all covered by this removal; none provides an exception to the restriction.

Rejection must occur when compiling the source, not when invoking the function. An unused function with a retired signature must therefore fail compilation. The same restriction applies to function expressions inside otherwise ignored top-level export expressions, including functions nested within other functions or compound expressions in the export. Whether the surrounding expression would normally be executed or compiled for execution must not exempt its parameter syntax from validation.

This restriction does not remove identifier-based variadic parameters or array spread at call sites. It also does not prohibit array and map literals as function arguments. Functions with named identifier parameters must continue accepting those values and may use retained destructuring declarations in their bodies.

Valid top-level export expressions outside a module must remain unexecuted. Validating signatures within ignored exports must not introduce evaluation of exported calls or their side effects.

## Features to Preserve

Preserve `:=` destructuring declarations at the top level and inside functions, loops, and conditional blocks. Retain ordinary lexical scope, unaffected outer bindings, closures over declaration bindings, and repeated declaration execution in loops.

- Array declarations bind by position. Map declarations bind by key and support shorthand bindings, renamed bindings, and combinations of those forms. Missing array positions and absent map keys bind `undefined` when no default is supplied. Surplus array elements do not require corresponding bindings.
- Declaration sources may remain literals, variables, or function-call results. Preserve the bound values and their existing types, their use in ordinary expressions, and subsequent declarations that depend on earlier results.
- Nested arrays, nested maps, and mixed array/map declaration patterns remain supported, including maps inside arrays and arrays inside maps. Nested defaults must continue working when an enclosing array position is missing.
- A final array rest element, written `...name`, collects the remaining array elements in order. Preserve empty remainders, rest-only patterns, nested rest elements, and defaults alongside a final rest element. This does not add defaults to the rest binding itself.
- Declaration defaults remain lazy and presence-sensitive. Evaluate a fallback only when its source position or key is absent. A present `undefined` value must remain `undefined` and must not trigger the fallback. When a fallback is needed, its result becomes the binding value and its side effects occur once for that binding.
- Preserve left-to-right binding and default evaluation, references to outer variables and earlier bindings, dependent default chains across nesting levels, and defaults on renamed map fields.
- Empty `[]` and `{}` declaration patterns remain valid and introduce no bindings. Destructuring remains declaration-only: plain `=` is invalid. Array rest elements must remain last, and map rest remains invalid.

Keep ordinary array/map literals, nested literal values, indexing, field access, and identifier-based functions unchanged. Preserve existing variadic collection of remaining arguments and array spread calls to ordinary functions; no additional variadic behavior is introduced by this task. Calls to ordinary fixed-arity identifier functions with missing or extra arguments must still compile and then fail at runtime, rather than being rejected during compilation.

## API Contract

Keep these public Go signatures unchanged:

- `func NewScript(input []byte) *Script`
- `func (s *Script) Compile() (*Compiled, error)`
- `func (c *Compiled) Run() error`
- `func (c *Compiled) Get(name string) *Variable`
- `func (v *Variable) Value() interface{}`

For source containing a retired parameter pattern, `tengo.NewScript([]byte(source)).Compile()` must return a non-nil `error` before program execution. No exact rejection message, nonempty `Error()` text, concrete error type, or new exported error class is required. A runtime failure is not a substitute for this compilation error.

Retained valid programs must continue compiling and running successfully and exposing their existing public values through `Get` and `Value`. Tengo `undefined` remains a nil public value. Ordinary fixed-arity argument-count failures must remain non-nil errors from `Run`; no diagnostic text is prescribed for those failures here.

Retain the required declaration diagnostic substrings: invalid plain-assignment destructuring must include `cannot use destructuring with =`, and a non-final array rest element must include `rest element must be last`. Map rest must continue producing a compilation error without a newly prescribed message.

These requirements specify language acceptance and observable execution behavior. They impose no particular parser/compiler strategy, private helper structure, AST representation, bytecode layout, or storage-identity guarantee.
