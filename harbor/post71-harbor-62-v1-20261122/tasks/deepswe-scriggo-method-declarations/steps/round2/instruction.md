## Task Description

Simplify Scriggo-defined methods to a value-receiver-only language model. Retire pointer-receiver method declarations compiled from Scriggo source while preserving value-receiver methods, native Go methods, and ordinary pointer operations.

Applications that need to mutate a caller-owned value can continue to use an ordinary Scriggo function with an explicit pointer parameter. This change removes a method-declaration capability, not pointers or mutation generally. It must not restore blanket rejection of method declarations or change the public build and execution APIs.

## Requirement Changes

A Scriggo method declaration with a pointer receiver must cause `scriggo.Build` to return a non-nil error. This applies to both named receiver syntax, `func (x *T) M()`, and unnamed receiver syntax, `func (*T) M()`. Reject the declaration even when it is unused or its body does not inspect or mutate the receiver.

The restriction applies to pointer receivers on defined non-struct types as well as structs, including defined scalar and slice types. It applies equally when a type also declares otherwise valid value-receiver methods: the presence of a retired declaration makes the source unacceptable.

Declaration rejection also retires the dependent Scriggo-source pointer-method capabilities. Addressability of a calling value must not make a pointer-receiver declaration acceptable, and neither a method expression nor an interface assignment may bypass the restriction. Programs containing such declarations must fail during Build, rather than build successfully and fail later during method lookup, invocation, or interface dispatch.

Keep the scope tied to the declaration’s origin and receiver form. Do not prohibit an expression merely because it involves a pointer type. Native Go pointer-receiver methods and ordinary pointer-taking Scriggo functions are outside this removal. No replacement constructor, adapter, annotation, or new public API is requested.

## Features to Preserve

Preserve the existing accepted behavior of value-receiver methods:

- Both named and unnamed value receivers remain supported. Methods on defined integer, string, boolean, struct, slice, map, array, channel, and function types continue to work within their existing language boundaries.
- Multiple methods may belong to one type, and different types may independently define the same method name. Receiver values and results must remain associated with the correct type and implementation.
- Methods retain their existing parameter and result behavior, including multiple ordinary parameters, multiple return values, and no-result methods with observable effects. Methods may access receiver fields, call other value methods or ordinary functions, and be called on zero values. Their results remain usable in arithmetic, conditions, and function arguments.
- Value-receiver method expressions `T.M` remain callable directly and after storage in a function variable. The receiver is supplied explicitly before the method’s ordinary arguments, and calls retain their existing results.
- Value-receiver implementations continue to satisfy matching interfaces and dispatch to the correct Scriggo implementation at runtime. Preserve assignment to native interfaces such as `fmt.Stringer`, conversion when passing a value to an interface-typed function parameter, implementation of `error`, repeated interface calls, and reassignment between compatible values. This includes compatible scalar and struct implementations.

Preserve invocation of native Go pointer-receiver methods on native pointers supplied through imported packages. A native mutator must still update the native object, and subsequent native method calls must observe that update. This boundary does not introduce a new requirement for automatic addressing of native non-pointer values.

Preserve explicit address-taking, dereferencing, and ordinary Scriggo functions accepting `*T`. Assignment through a scalar pointer must remain visible to the caller. An ordinary function taking a pointer to a defined slice must also be able to assign an appended slice through that pointer; subsequent calls and caller-side reads must observe the replacement header, updated length, and element contents. These operations must not require a method declaration.

## API Contract

Keep `scriggo.Build(fsys fs.FS, options *scriggo.BuildOptions) (*scriggo.Program, error)` unchanged. Source continues to be supplied through `fs.FS`, and native package declarations remain available through `BuildOptions.Packages` and the existing `native.Packages` API. Accepted programs continue to execute through `Program.Run`, including `program.Run(nil)`, with their existing observable results and successful execution returning a nil error.

For a retired pointer-receiver declaration, the required public result is a non-nil error returned by Build. No exact diagnostic wording, new error type, or particular compiler phase is prescribed. Rejection must not be deferred until Program.Run. No executable program is required for rejected source.

Retain existing negative receiver boundaries: methods on non-local predeclared types, pointer-to-pointer receiver declarations, and undefined receiver types remain invalid. Source containing a retired pointer declaration remains invalid even if it also attempts an invalid value-type method expression or an incompatible interface assignment; this change must not make either program acceptable.

The contract concerns source acceptance and observable execution, not private method metadata, registry layouts, runtime callbacks, helper names, or unused internal aliases. Preserve unrelated existing language and API behavior without requiring obsolete pointer-method implementation details to remain.
