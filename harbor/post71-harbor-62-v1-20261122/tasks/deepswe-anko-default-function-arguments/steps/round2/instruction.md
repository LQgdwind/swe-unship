## Task Description

Retire runtime execution of Anko’s nil-coalescing operator, `??`, while retaining its syntax and public parse representation. The embedding product now uses explicit conditionals for fallback logic so that implicit fallback cannot hide operand failures.

This is a VM evaluation change, not a language-syntax removal. Valid programs containing `??` must still parse, including occurrences in parentheses and function parameter defaults. Execution must reject the operator only when evaluation actually reaches it. Keep the existing default-argument feature and surrounding parser, VM, environment, and core-loading behavior intact.

## Requirement Changes

When evaluation reaches an `ast.NilCoalescingOpExpr`, raise an ordinary expression-level runtime error before evaluating either operand. This replaces all successful runtime selection and fallback behavior of `??`; it must not recover from operand errors or choose an operand’s value.

The rejection must occur before operand work, including function calls and identifier or type resolution through an environment’s external lookup interface. Neither operand may produce side effects, and rejection itself must not delete or alter existing environment bindings. Apply this behavior to both parser-produced expressions and directly constructed public ASTs, including execution with nil VM options.

Use the existing script exception-handling semantics. A surrounding `catch` must be able to handle the rejection and allow the program to complete successfully. An unhandled rejection must escape the VM as a non-nil runtime error. Do not make every program containing the operator fail regardless of control flow.

A function declaration containing `??` in a default expression remains valid. If an omitted argument causes evaluation to reach that operator, runtime rejection is required. Supplying an explicit argument must continue to bypass the unused default. Rejecting the declaration during parsing or function creation is not a substitute for rejecting the reached expression.

## Features to Preserve

Preserve default parameters written as `name = expression` and their existing binding semantics:

- Omitted trailing fixed arguments receive their declared defaults; supplied arguments override defaults without evaluating them.
- Evaluate omitted defaults at call time, from left to right. Later defaults can read earlier supplied or defaulted parameter bindings and visible variables. Changes to visible variables before a call must be observed rather than captured as declaration-time values.
- Retain expression-valued defaults, including arithmetic, collection expressions, length expressions, and ordinary function calls. Effectful call defaults execute anew when omitted on successive calls and do not execute when overridden.
- Keep defaults working in named functions, anonymous functions, module functions, and functions introduced through the core `load` builtin.
- A trailing variadic parameter may follow defaulted fixed parameters. Preserve empty variadic collection when no additional arguments are supplied and ordered collection of additional arguments, including their existing native leaf-value types.
- Missing required arguments remain runtime errors. Preserve established non-variadic argument-count behavior, including successful spread calls that ignore surplus values. Where an argument-count rejection is required, its accompanying result value is unspecified.
- A defaulted fixed parameter cannot precede a fixed parameter without a default, and a variadic parameter cannot declare a default. Reject these declarations during parsing with an error containing `invalid default argument declaration`. No returned partial-AST shape or execution behavior is specified for these rejected declarations.

Preserve lazy ternary evaluation: only the selected branch executes. An unselected branch containing `??` or an otherwise failing lookup remains harmless. Ordinary thrown errors and failed lookups must remain catchable under existing exception semantics.

Keep unrelated operator, comparison, control-flow, environment, import, loading, and command-line behavior unchanged. In particular, preserve existing interactive results and diagnostics on their respective output streams, multiline continuation, persistent context, recovery after errors, and normal quitting. This task does not require a new interactive protocol or changes to existing prompts.

For an argument-count rejection, the accompanying result value is unspecified. Preserve the established spread-call behavior for non-variadic functions, including ignored surplus spread values where already supported. Reject disallowed defaults before resolving or evaluating their operand; this does not prohibit normal name resolution needed to declare or invoke a function.

## API Contract

Retain these public interfaces:

- `parser.ParseSrc(src string) (ast.Stmt, error)`.
- `parser.Parse(s *parser.Scanner) (ast.Stmt, error)` and `(*parser.Scanner).Init(src string)`.
- `ast.NilCoalescingOpExpr`, with `LHS` and `RHS` operands of type `ast.Expr`.
- `vm.Run(e *env.Env, options *vm.Options, stmt ast.Stmt) (interface{}, error)` and the existing context-aware execution boundary.

Both parser entry points must continue accepting valid retained coalescing syntax. For ordinary top-level coalescing expressions, retain the public `ast.StmtsStmt` → `ast.ExprStmt` → `ast.NilCoalescingOpExpr` representation and its operand expressions. Top-level parenthesized expressions retain an intervening `ast.ParenExpr` with the coalescing expression in `SubExpr`. Preserve existing literal operand values and native representations.

Defaults containing coalescing, with or without parentheses, must parse through both entry points. Their internal storage or lowering is unrestricted; no reflection reachability, stored occurrence count, or internal parenthesis-layout requirement is imposed. This change adds no scanner-reuse, source-position, or diagnostic-presentation guarantee.

For reached coalescing, require a non-nil error only when rejection escapes script handling. No exact rejection message, concrete error type, or accompanying result value is specified. Successful retained behavior keeps its existing runtime values and native scalar types; ordered variadic contents do not impose an additional concrete Go container type. The solution must work with the checkout’s available toolchain without requiring external parser generators to regenerate checked-in artifacts.
