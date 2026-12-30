## Task Description

Retire lauf's QBE code-generation backend while retaining its public C API as a diagnostic-only compatibility interface. The product will continue to support bytecode execution and human-readable dumps without maintaining a second compilation target and its bundled host-runtime bindings.

Existing C clients must still be able to include the QBE public header, construct its options and extern-entry structs, and link against its exported symbols. Calling the backend must report its retirement through the supplied writer rather than generate QBE intermediate language. This is a capability deletion confined to QBE generation; do not repair unrelated defects or expand other capabilities.

## Requirement Changes

Remove production of QBE IL through `lauf_backend_qbe`, including function and global-data emission, export linkage, signature-to-QBE-ABI mapping, tuple declarations, and builtin-to-extern substitution. Remove the bundled default QBE runtime bindings rather than leaving the former binding table available as the default.

The replacement behavior is precise:

- `lauf_backend_default_qbe_options.extern_fns` is `NULL`, and `extern_fns_count` is zero.
- Every invocation of `lauf_backend_qbe` appends exactly `QBE backend has been retired.\n` to the supplied writer, where `\n` denotes a single newline byte. No leading whitespace, extra blank line, generated IL, or other output accompanies this notice.
- The notice is emitted once per invocation, not once per module entity. Empty modules and modules containing only declarations still receive the notice. Defined functions, defined globals, and mixtures of both receive the same notice regardless of how many entities are present.
- Function export status and output counts do not reactivate generation. There must be no function definitions, export markers, return-ABI signatures, or tuple declarations.
- Defined globals, including explicit-data and zero-initialized globals with read-only or read-write permissions, do not produce QBE data sections.
- Valid, explicitly populated custom extern tables remain accepted for compatibility but have no effect on the notice. Builtin calls do not produce mapped-symbol references or other QBE call output.

Output remains append-only. Repeated calls on the same string writer accumulate repeated notices in invocation order. If the writer already contains human-readable dump output, those existing bytes remain unchanged and precede the appended notice.

The notice must be observable through the existing string, file, and stdout writer destinations. File output is complete after writer destruction; stdout output is observable with ordinary stdout flushing. Retirement must not introduce a dependency on the `qbe` executable or any native compilation step.

## Features to Preserve

Preserve the existing non-QBE public behavior. In particular, the removal must not disrupt module and builder APIs, bytecode execution, program linking and native definitions, runtime memory and process APIs, the text frontend, readers, or standard-library builtins. Their existing semantic boundaries remain unchanged; this task does not add broader guarantees for unrelated operations.

The adjacent dump, execution, and writer boundaries are especially important:

- `lauf_backend_dump` continues to produce nonempty human-readable output containing the name of a defined, builder-produced function. Preserve both the existing default dump-options interface and explicitly supplied valid options. Unrelated whitespace and complete dump formatting are not newly fixed by this change.
- `lauf_backend_dump_chunk` continues to identify the owning module and render the built chunk's input/output signature using `IN => OUT` notation, together with its return terminator.
- Builder-produced bytecode continues to execute through `lauf_vm_execute_oneshot`, returning multiple values in bottom-to-top stack order. QBE aggregate-return removal must not change interpreter result ordering or remove multiple-result execution.
- Bytecode continues to store and load a whole runtime value through a defined read-write global using `lauf_asm_type_value`. Removing QBE data emission must not remove interpreter global-memory access.
- The interpreter's actual `lauf_lib_heap_alloc` builtin remains usable and returns an address suitable for storing and loading a runtime value. Removing QBE allocator bindings does not remove the builtin or its interpreter execution.
- A fresh string writer exposes an empty, non-NULL C string and subsequently accumulates backend output. Human-readable dump output remains available through string writers, persists through file writers after destruction, and reaches stdout through stdout writers with ordinary flushing. Preserve existing writer ownership and destruction behavior without adding pointer-lifetime guarantees across subsequent writes.

Keep the public module export operation available even though export status no longer affects the retired backend.

## API Contract

Retain `lauf/backend/qbe.h` and its C-compatible declarations and linkage. The compatibility entry point remains `void lauf_backend_qbe(lauf_writer* writer, lauf_backend_qbe_options options, const lauf_asm_module* mod);`. It returns no status value; retirement is reported solely by appending the exact notice to `writer`, not by aborting, throwing an exception, or making the interface unavailable.

Preserve these public struct layouts and field types:

- `lauf_backend_qbe_extern_function` contains `const char* name` followed by `const lauf_runtime_builtin* builtin`.
- `lauf_backend_qbe_options` contains `const lauf_backend_qbe_extern_function* extern_fns` followed by `size_t extern_fns_count`.
- `lauf_backend_default_qbe_options` remains an exported constant of type `lauf_backend_qbe_options`, with the empty-binding representation specified above.

The supported call boundary consists of valid public writers, well-formed modules constructed through the existing public APIs, and consistent options pointer/count pairs. Both empty options and valid custom extern tables are accepted. No new behavior is specified for invalid handles, malformed modules, inconsistent pointer/count pairs, or unwritable destinations.

Retain the existing writer constructors, `const char* lauf_writer_get_string(lauf_writer* string_writer)`, and `void lauf_destroy_writer(lauf_writer* writer)`. The string getter exposes accumulated output as a C string; it does not change the backend's `void` return contract. Preserve the existing dump entry points and the boolean success return of interpreter execution. Existing C clients using the public headers and libraries must continue to compile and link; deleting declarations or exported symbols is not an acceptable form of retirement.
