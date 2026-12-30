## Task Description

Update the pure-Python `fparser` package to restore interface-block parsing deferred from round one and retire automatic acceptance and expansion of semicolon-separated statements in the fparser2 string-parser pipeline.

Tools using this pipeline must supply statements on separate logical source lines rather than rely on the parser to expand several statements sharing one logical line. This is a deliberate capability removal, not a change to Fortran’s context-sensitive treatment of keywords. Interface restoration and semicolon retirement are separate changes: restoring interfaces must not restore semicolon expansion.

Preserve the remaining original parser functionality, canonical source reconstruction, public imports, and offline installation support.

## Requirement Changes

Restore parsing and complete canonical reconstruction of supported interface blocks in both fixed-form and free-form input. This includes interface bodies declaring subroutines or functions, multiple bodies within one interface block, named generic interfaces with module-procedure lists, and interfaces in supported module, routine, and program specification parts. Preserve canonical casing, source names, indentation, declaration formatting, and surrounding program units.

In the documented string-parser pipeline, a logical source line containing multiple nonempty Fortran statements separated by an unquoted `;` must no longer parse successfully or expand into separate statement nodes. The complete `parser(reader)` call must raise `ValueError` or a subclass. No particular exception message is required.

This rejection applies across supported contexts, including consecutive executable statements, declaration-to-execution transitions, structured `IF` branches, boundaries between program units, host-to-contained-procedure transitions, fixed-form labelled loops, and restored interface bodies. Labels in fixed-form input retain their documented source-column interpretation.

Continuation joining remains part of source processing. Both free-form and fixed-form continuations that assemble semicolon-separated statements into one logical line fall under the rejection rule. Ordinary continuation of a single statement remains supported.

Rejection must cover the complete input. A valid program unit preceding an offending later unit must not cause the parser to return only the valid prefix. Successful or partial trees, silent dropping of offending source, `StopIteration`, and exceptions outside the `ValueError` family do not satisfy the contract.

The boundary is observable rejection and non-use of the retired capability. Implementation structure is not prescribed, and effect-free private preparation before rejection is not prohibited. Such preparation must not make the retired syntax succeed or provide a fallback or option that bypasses rejection through this pipeline. Do not introduce broader retirement rules or changes to unrelated parsing modes or internal interfaces. Empty semicolon segments and standalone leading or trailing semicolons without multiple nonempty statements are outside this retirement contract; no additional policy for them is required.

## Features to Preserve

All original functionality other than semicolon-separated statement expansion remains required. In particular:

- Preserve ordinary modules, programs, routines, contained procedures, declarations, assignments, derived types, and the existing supported control-flow and I/O constructs. Retain ordinary separate-line statements and consecutive program units.
- Preserve context-sensitive keyword recognition. Words that can start Fortran statements must remain usable as ordinary identifiers in previously supported contexts, without losing declarations or assignments.
- Preserve free-form and fixed-form continuation of single statements, identifier source case, fixed-form labels, and existing canonical reconstruction outside the retired capability.
- Treat semicolons inside character data as data, not statement separators. Preserve semicolon-containing initializer values in single- and double-quoted literals, including embedded delimiters represented by doubled quotes. Equivalent delimiter spelling is acceptable when it preserves the decoded character value and required surrounding formatting. Do not truncate, remove, or normalize away character data. A quoted semicolon does not exempt a separate genuine separator on the same logical line from rejection.
- Treat semicolons inside comments as comment content. With `ignore_comments=False`, preserve requested comment content and its executable-code context. An assignment’s trailing comment may serialize inline or as a standalone comment, but the assignment prefix must remain. Fixed-form comment markers may normalize to ordinary comment spelling. Disregarding comments, the reconstructed executable code must retain the complete canonical program, including names, statement order, and indentation. Comment-bearing output must itself have no blank lines or trailing newline. Comments must not break valid continuation, declarations, or character data.

Do not use the semicolon change as permission to weaken adjacent parsing or formatting behavior. Interface-block parsing is restored in this round, while ordinary module, routine, declaration, and contained-procedure functionality remains intact.

## API Contract

Preserve `ParserFactory` from `fparser.two.parser`, `FortranStringReader` from `fparser.common.readfortran`, and `FortranFormat` from `fparser.common.sourceinfo`.

The affected pipeline creates a parser with `ParserFactory().create(std="f2008")`, constructs `FortranStringReader(source, ignore_comments=False)`, explicitly sets `reader.set_format(FortranFormat(is_free, False))`, and calls `tree = parser(reader)`. Here `is_free=True` selects free-form input and `is_free=False` selects fixed-form input. Support this use with fresh parser and reader instances. No change to reader defaults is required. Preserve API signatures and ordinary parser-factory behavior, including its existing default standard selection.

For accepted source, `str(tree)` must reconstruct the complete canonical document. Preserve uppercase Fortran keywords, source-case identifiers, two-space indentation per nesting level, existing operator and comma spacing, declaration formatting, column-one statement labels, and consecutive top-level units without inserted blank lines. Output must contain neither blank lines nor a trailing newline. Preserve the existing form-specific treatment of ending statements, including reconstruction of bare fixed-form `END`.

For retired semicolon-separated input, the exception must arise during the complete `parser(reader)` call, rather than returning a tree that fails only when converted to a string. This contract does not introduce an exact error-message requirement or a universal ban on private computation before rejection.

Keep the package pure Python with no third-party runtime dependencies. The environment is offline; do not download dependencies. Preserve installation through `setup.sh` and package metadata supporting `pip install -e . --no-build-isolation`. The package must remain importable as `fparser` and expose `fparser.__version__`. Preserve the existing package layout, public imports, and unrelated behavior.
