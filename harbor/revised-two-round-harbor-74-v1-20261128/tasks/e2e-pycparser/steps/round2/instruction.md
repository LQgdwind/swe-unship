## Task Description

Starting from the supplied round-one pycparser implementation, restore parsing of K&R function definitions with separately declared parameter types, and independently restrict parser input to positional initialization by retiring designated-initializer parsing.

Round one deferred only this original K&R parsing requirement; modern functions, the public AST model, visitors, and code generation remain available. Round two must implement the deferred functionality while applying the initializer restriction below. Restoring K&R parsing does not authorize designated initializer input.

Keep this a focused change to the existing pure-Python package. The environment is offline; use the standard library only and do not install dependencies.

## Requirement Changes

Restore K&R function definitions whose parameter types are declared between the function declarator and its body. Retain the identifier parameter list and its source order in the function declarator, and populate `FuncDef.param_decls` with the corresponding ordered, typed `Decl` nodes. Preserve declarator structure and source coordinates. Support scalar, pointer, grouped, array, and function-pointer parameter declarations, including parsing, C generation, and reparsing of these definitions.

Separately declared parameters have function-local scope: they remain visible inside the function body and must not contaminate subsequent declarations in the same translation unit, including later typedef declarations. Preserve typedef/identifier disambiguation, coexistence with modern function definitions, and parser reuse across successful and failed parse calls.

Separately, designated initializer items must now raise the existing `pycparser.c_parser.ParseError` at the public `CParser.parse` boundary instead of successfully returning an AST. This includes field and array designations, successive designators, and mixed member/index paths.

Apply this restriction throughout initializer lists: at any item position, after positional items, inside recursively nested lists, and when designated items contain further nested initialization. It also applies inside compound literals, including those used as declaration initializers or return expressions.

Do not silently discard a designation, omit its initializer item, or reinterpret it as positional initialization. Rejection must use the existing parser exception API, not an import failure, a missing AST class, or an unrelated runtime exception. No new exact error wording or coordinate formatting is required for this rejection.

Retire only initializer designation syntax. Do not turn this into a blanket rejection of periods, brackets, braces, member access, subscripting, or compound literals. Do not add an alternate parsing mode or broaden unrelated grammar behavior. No private-computation or internal-call restrictions are introduced.

## Features to Preserve

All original lexer, AST, visitor, parser, error, coordinate, and generator requirements remain required outside the explicitly changed parsing boundaries.

Preserve positional initialization through parsing, generation, and reparsing:

- Aggregate initialization remains an `InitList` with initializer expressions in source order.
- Recursively nested positional lists retain their nesting, order, and values.
- Positional compound literals remain `CompoundLiteral` nodes with an `InitList` initializer, including when returned from functions.
- Scalar brace initialization remains an `InitList`, rather than being flattened into a scalar expression. Constants retain their existing type and source-text value conventions.

Ordinary member access and array subscripting remain accepted and retain their AST shapes and values across generation and reparsing. Preserve `StructRef` with its `.` or `->` distinction, and `ArrayRef` with its base and subscript children. Preserve casts, function-pointer calls, `sizeof`, address-of and dereference, conditional expressions, operator precedence, compound assignments, and ordered comma expressions represented by `ExprList`.

Keep the existing declaration, type, and scope behavior: multi-word specifiers, qualifiers and storage classes, pointer/array/function declarator nesting, multidimensional and variable-length arrays, qualified array parameters, variadic parameters, function-pointer parameters and typedefs, complex function-returning-pointer declarators, and declarations inside function bodies. Preserve typedef shadowing and identifier disambiguation. Modern parameter declarations and empty argument lists remain supported; the `FuncDef` node and its `param_decls` field remain part of the public AST API.

Preserve struct, union, and enum handling, including nested types, anonymous members, bitfields, flexible arrays, expression-valued enumerators, and the distinctions between forward declarations, empty bodies, and full definitions. Existing statement handling, C99/C11 features, lexer behavior, diagnostics, source coordinates, and generation workflows remain unchanged, including qualifier placement and `_Atomic` generation/reparsing.

Programmatic AST construction remains independent of parser input acceptance. Keep `NamedInitializer` construction, its AST representation and visitor traversal, and generation of member and index designations. Likewise, retain programmatic construction and generation of K&R definitions.

## API Contract

Keep existing public imports and constructor compatibility intact. `pycparser.CParser` remains the public re-export of the parser class. Its parsing interface remains `parse(text: str, filename: str = "", debug: bool = False) -> c_ast.FileAST`; the deprecated `debug` argument remains accepted and unused. Supported input returns a `FileAST`, and designated initializer input raises the existing `pycparser.c_parser.ParseError`.

For restored K&R definitions, `FuncDef.decl` retains the identifier parameter list, `FuncDef.param_decls` contains the ordered typed declarations, and `FuncDef.body` contains the function body. Existing AST constructors, attributes, child traversal, mutation, coordinates, `NodeVisitor`, and display behavior remain unchanged.

`pycparser.c_generator.CGenerator(reduce_parentheses=False).visit(ast)` continues to return C source as a string. Supported positional initializer forms and restored K&R definitions must retain their relevant AST content through generation and reparsing.

`pycparser.c_ast.NamedInitializer` remains constructible with its existing `name`, `expr`, and coordinate arguments. Its `name` sequence contains designator nodes, and `expr` contains the initializer expression. Clients may place member- or index-designated nodes inside complete programmatically constructed declaration ASTs and generate C without parsing first. Preserve member-selection and bracket syntax and the conventional single-space-separated ` = ` operator before the initializer expression; do not impose additional whitespace changes.

Generated designated-initializer text is intentionally outside the parser's new input profile. Generator support must not imply parser acceptance, and parser rejection must not disable this independent AST-generation capability.
