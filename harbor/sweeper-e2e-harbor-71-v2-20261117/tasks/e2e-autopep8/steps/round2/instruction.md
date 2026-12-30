## Task Description

Update autopep8 so teams can use aggressive layout formatting without enabling the expression, exception-handler, callable-definition, and string-literal repairs being retired here. Remove repair support for E711, E712, E713, E714, E721, E722, E731, and W605 while preserving the repeatable `-a` / `--aggressive` option and unrelated formatting capabilities.

The public boundary is the installed `python -m autopep8` command-line interface. This is a selective removal, not a redesign or expansion of the formatter. Continue using pycodestyle for violation detection; do not disable detection or unrelated fixes to prevent the removed transformations.

## Requirement Changes

Retire these repair capabilities completely:

- E711: rewriting equality or inequality comparisons with `None` into identity comparisons.
- E712: simplifying equality or inequality comparisons with boolean literals into truth tests or negated truth tests.
- E713 and E714: normalizing negated membership and identity expressions.
- E721: replacing type comparisons with `isinstance` expressions.
- E722: adding an exception type to a bare exception handler.
- E731: converting a lambda assignment into a function definition.
- W605: rewriting invalid escape sequences inside string literals.

The removals apply regardless of aggressiveness, including levels one, two, and three. Explicit selection of any retired code through `--select` remains accepted but must not restore its repair or produce a usage error. If no other enabled fix applies, source containing a retired violation must be returned unchanged with exit status 0 under ordinary formatting invocation.

Remove all eight codes from `--list-fixes`. Discovery must no longer advertise these unavailable repairs.

The deletion must compose with enabled formatting. Operator spacing may still change a line containing a retired comparison violation, but the comparison itself must not be rewritten. Retaining E704 must not cause a lambda assignment to become a function definition at level three: formatting an existing definition remains supported, while manufacturing one through the retired lambda conversion does not.

## Features to Preserve

Keep default formatting conservative. Ordinary assignment and comparison spacing still formats, while default-ignored arithmetic spacing remains untouched. Preserve the established default-mode handling of triple-quoted string contents while formatting surrounding assignments. Retain the existing aggressive composition behavior around multiline strings without introducing a stronger guarantee that aggressive whitespace cleanup preserves every character inside every multiline literal. Formatting already-normalized output must remain idempotent.

Preserve the existing whitespace and layout capabilities: bracket, call, subscript, comma, colon, keyword, operator, parameter-default, and comment spacing; tab and block indentation; blank lines around top-level, class, and nested definitions; removal of blank lines after decorators; split imports and compound statements; redundant semicolon and bracketed backslash removal; trailing whitespace cleanup; final-newline insertion; and trailing-blank-line removal. These operations must continue to compose in modules, classes, methods, nested functions, and collection comprehensions.

Continuation indentation retains its existing visual and hanging alignment, including nested brackets, continuation comments, and closing brackets. Ordinary hanging continuations use four-space indentation increments; hanging function parameters retain their eight-space double hang. Visual continuation alignment remains governed by the corresponding opening bracket, including when returning from an inner bracket to an enclosing one.

Aggressive layout remains active. A single `-a` still enables arithmetic operator spacing. At level two, retain structure-aware long-line reflow for calls, nested calls, nested collections, function signatures, and method bodies. Preserve one-element-per-line reflow, existing nesting indentation, and closing brackets attached to the final element in these supported forms. Function-signature reflow retains the double hang. Default physical shortening and backslash fallback remain available, including fallback for long subscript expressions. Backslash fallback keeps the binary operator at the end of the preceding line, followed by a space and backslash, and indents the continuation by four spaces. Preserve configurable maximum line length, defaulting to 79, and existing aggressive wrapping of ordinary long comments.

E402 import relocation remains supported, moving misplaced module-level imports above preceding executable code while keeping a leading module docstring and future imports ahead of relocated imports. Do not introduce a relative-order guarantee for multiple relocated imports.

E704 retains its aggressiveness threshold: an existing one-line function definition remains one line at level two and is split into an indented body at level three. Ordinary whitespace formatting of such definitions remains available at lower levels.

Keep the established formatting-control boundaries. Selecting E225 must not also split comma-joined imports. Ignoring the E1 category preserves indentation while allowing assignment spacing. In the supported assignment-formatting flow, a `# fmt: off` / `# fmt: on` region remains untouched and formatting resumes afterward. Both `--line-range` and `--range` retain inclusive, one-indexed boundaries, leaving assignment lines outside the requested range unchanged. Do not expand these obligations into new behavior for unsupported control combinations.

## API Contract

Continue supporting `python -m autopep8 [OPTIONS] FILE` and standard input through a single `-` argument. Standard-input mode writes formatted source to stdout. Default single-file mode writes formatted source to stdout without modifying the file. Ordinary `--in-place` operation rewrites the file and leaves stdout empty. `--diff` leaves the file unchanged and emits a unified diff with `original/<path>` and `fixed/<path>` header labels using the supplied path. Recursive in-place formatting continues reaching Python files in subdirectories.

Successful formatting exits 0 by default, whether or not source changes. With `--exit-code`, changed standard input or changed in-place file content exits 2; clean standard input and a clean file in diff mode exit 0. Standard-input output is still emitted when the status is 2. A missing input file remains an I/O error with exit status 1.

Preserve exit status 99 for omitting input without requesting discovery, combining stdin with diff mode, combining diff and in-place modes, and requesting recursion without diff or in-place mode. No new diagnostic-text requirement is introduced.

`--aggressive` remains a repeatable count option with default level zero; `-a`, `-aa`, and `-aaa` retain their parsing. Existing selection, ignore, range, output, and traversal options remain available.

`--list-fixes` requires no file argument, exits 0, and prints supported fixes in sorted `CODE - description` form. Exclude all retired codes while retaining unaffected entries, including these exact descriptions: `E101 - Reindent all lines.`, `E225 - Fix missing whitespace around operator.`, `E501 - Try to make lines fit within --max-line-length characters.`, and `W291 - Remove trailing whitespace.`

Internal function names, import aliases, and module organization are not contractual; obsolete internal interfaces need not remain.
