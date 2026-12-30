## Task Description

Restore Feral’s original integer-range iteration requirement, which was deferred from round one, and retire the built-in `Path.fmt(fmtStr)` convenience API. These are separate changes: restoring integer iteration must not depend on or revive Path formatting.

Feral is a dynamically typed language implemented by a C++20 interpreter. Keep the existing compiler, VM, prelude, standard-library loading, and installed runtime working. Supported scripts that do not use the retired capability must continue executing normally.

Path inspection and composition must remain available through explicit component accessors, path joining, and ordinary string composition. This is a focused capability removal, not a removal of Path values or general string formatting. The final authored and installed preludes must no longer expose or document the built-in Path formatter. In this repository, its declaration and documentation are in `lib/prelude/prelude.fer`; equivalent implementations need not retain that internal layout.

## Requirement Changes

Restore global `irange(a, b [, step])`, producing integers from `a` toward `b`, excluding `b`. The default step is `1`; explicit positive and negative steps support ascending and descending traversal respectively. Equal bounds and bounds opposed to the step direction produce no elements. The returned iterator supports direct `next()` calls and ordinary `for-in` consumption. Exhaustion returns `nil`, including on subsequent calls. Separate iterators maintain independent traversal state. This functionality was omitted from round one and is required in this round; integer arithmetic and other existing iterators remain supported.

Retire the entire built-in `Path.fmt` string-argument capability, including the path-specific `$s`, `$p`, `$d`, `$f`, `$b`, and `$e` shorthand language. Calls with individual shorthand requests, composite templates, or text without substitutions must raise an ordinary, catchable runtime error. They must not return an expansion, return the input unchanged, or return `nil`. No partial formatter or identity-output fallback may remain available through the built-in operation.

Rejection must occur during execution of the call. An enclosing `or` block must be able to handle the error, return a recovery value that becomes the failed expression’s value, and allow subsequent statements and successful script completion. A missing-method or unsupported-operation error is acceptable; diagnostic wording is implementation-defined. Startup failure, a malformed prelude, or an uncatchable interpreter failure does not satisfy this requirement.

This retirement concerns only the built-in operation. User-defined associated methods named `fmt` on Path remain permitted and must dispatch normally. No replacement formatting signature is required. This task adds no separate contract for non-string arguments, undocumented optional forms, escaping, or unknown shorthand handling.

## Features to Preserve

Preserve the explicit Path operations adjacent to the retired formatter:

- Ordinary relative strings can still be converted to Path values and back to their existing textual representation without the referenced filesystem entry needing to exist.
- `parent().str()` still exposes the parent-directory text. This does not add a concrete parent-result type, freshness, or mutation-isolation guarantee.
- `file()`, `fileName()`, and `fileExt()` retain their component meanings and return new, independent Path values. Mutating a returned leaf value must not change the receiver or another simultaneously retained result. This independence also applies to empty extension results. Later accessor calls must neither overwrite retained results nor inherit their mutations.
- Joining a Path with either a string or another Path retains the joined component text and leaves the original base unchanged. The joined value remains usable through the component accessors.
- Path classification retains the existing textual observations for ordinary relative file paths, slash-rooted absolute file paths, and empty paths, within the boundary specified below.

Keep `Str.fmt` as a separate public operation. With explicit opening and closing delimiters and an explicit callback returning a string, it continues substituting the callback’s result for enclosed template content while retaining surrounding text.

Preserve supported script execution and unrelated language behavior: lexical forms and comments; expression precedence, operators, and short-circuiting; control flow and scope; deferred execution order; function arguments and partial-application closures; structs and associated methods/operators; enums; runtime type introspection; and existing string, vector, and map operations. Preserve imports of `std/io` and `std/assert`, output ordering and newline behavior, raised-message propagation, and expression-level error recovery. These APIs retain their existing supported boundaries rather than acquiring new functionality through this task. All original requirements not explicitly changed here remain in force.

In particular, fresh declarations in an executed `inline if` remain visible in the enclosing scope. Ordinary blocks retain local shadowing and keep block-local declarations inaccessible afterward, with access errors recoverable through normal error handling. No same-scope duplicate-declaration rebinding guarantee is added. Deferred expressions retain reverse scheduling order on normal function return, before execution resumes in the caller.

## API Contract

- `irange(a, b [, step])`: accepts integer bounds and an optional integer step, defaulting to `1`, and returns an integer iterator. With a positive step, successive values remain below `b`; with a negative step, they remain above `b`. Equal or direction-opposed bounds yield an empty traversal. The iterator’s `next()` returns the next integer or `nil` when exhausted, and it integrates with ordinary `for-in` loops. Interleaved use of separate iterators must not interfere with their traversal state.
- `Path.fmt(fmtStr)`: no supported built-in callable remains for string arguments. Invocation raises a recoverable runtime error with implementation-defined wording. User-associated replacements remain supported.
- `Str.path() -> Path` and `Path.str() -> Str`: retain construction and textual conversion for ordinary relative paths without a filesystem-existence prerequisite. No additional normalization edge cases are specified.
- `Path.file() -> Path`: returns the leaf name including its extension as a new independent Path.
- `Path.fileName() -> Path`: returns the leaf stem without its extension as a new independent Path.
- `Path.fileExt() -> Path`: returns the extension including its leading dot, or an empty Path when no extension is present, as a new independent Path. Existing clearing and ordinary same-type assignment remain available for returned leaf values.
- `Path.parent()`: remains callable, with `.str()` exposing parent-directory text; no stronger ownership or result-type contract is introduced.
- `Path / Str` and `Path / Path`: retain joined text and base nonmutation. This preservation does not add join-result allocation, concrete result-type, or returned-result mutation guarantees, nor does it introduce requirements for string division or Path assignment-joining.
- `Path.empty()`, `isAbsolute()`, `isRelative()`, `hasRoot()`, `hasFile()`, and `hasFileExt()`: preserve existing textual classifications. A nonempty ordinary relative file path with an extension reports nonempty, relative, not absolute, no root, a file, and an extension. A slash-rooted absolute file path reports absolute, not relative, and a root. An empty path reports empty. No new concrete runtime return-type restriction, drive-letter convention, platform-specific root behavior, or filesystem-state guarantee is added.
- `_type_()`, `_isType_(t)`, and `ref(v)` remain available through their existing public semantics. The Path type obtained through introspection supports user-associated `fmt` registration with normal receiver binding and returned results.
- `Str.fmt(open, close, callback)` remains supported with all arguments explicit. No default-delimiter, callback-input, callback-result-conversion, or optional-argument requirements are added.

Normal `or` handling remains unchanged: errors invoke the handler and use its returned recovery value; successful expressions bypass the handler and retain their value.

Retain the existing installed runtime contract, including `/usr/local/bin/feral`, its libraries, and the prelude at `/usr/local/lib/feral/prelude/prelude.fer`. Running a supported script succeeds with exit status zero; uncaught errors retain nonzero termination and stderr diagnostics.
