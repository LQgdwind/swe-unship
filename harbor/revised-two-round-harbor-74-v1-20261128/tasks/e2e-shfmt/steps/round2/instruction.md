## Task Description

Complete the second round of the Go shell formatter `shfmt`. The first round implements the original formatting task except list-only file checking. This round restores that deferred capability and retires the original opt-in simplification and minification transformations, while keeping their flags accepted for compatibility.

The result must remain a deterministic, readable formatter for POSIX shell, Bash, and mksh programs. Continue to provide `go.mod` and `setup.sh`, with the latter building the executable at `/app/shfmt`. The build must work offline using only Go's standard library and local implementation packages, without third-party modules or downloads. Package layout is unrestricted; the contract is the command-line behavior.

## Requirement Changes

Restore `-l`, the original list-only checking mode. For each explicit input file, compare its current bytes with the canonical formatted result under the selected options. Suppress formatted program output and print only differing paths, each followed by a newline. Return status `1` if any file differs; if all files are already canonical, print nothing and return status `0`. Continue checking subsequent files after finding a difference, preserving argument order. Do not modify the input files.

List checking must use the round-two formatting rules. It must honor indentation and other retained formatting options, and neither compatibility flag may make an otherwise canonical file count as different merely by enabling a retired transformation. Parsing failures remain errors, not ordinary formatting differences; do not report a malformed file as a differing path or emit partial formatted source.

Keep `-s` accepted, but stop applying the five originally specified simplification rules:

- Retain variable dollar sigils in arithmetic expressions.
- Retain redundant arithmetic parentheses rather than simplifying them away.
- Retain quoted test operands rather than removing their quotes.
- Retain explicit negation of unary string tests rather than merging it with the test operator, in either direction between `-n` and `-z`.
- Retain escaped double-quoted literal forms rather than shortening them to single-quoted forms.

Keep `-mn` accepted, but stop producing minified output and stop making it imply simplification. Use ordinary canonical keyword separators, indentation, comment handling, and blank-line handling. Preserve comments and canonical interior blank lines. Normal blank-line normalization still applies; this does not require retaining arbitrary source whitespace.

Both flags are compatibility no-ops with respect to these retired transformations, not requests to bypass formatting. Noncanonical spacing must still be normalized. Explicit indentation must still apply to nested statements, including with `-mn`. Both flags must still parse their input and reject malformed programs.

These changes concern the specified CLI transformations only. They do not introduce a public Go library API, require a particular internal implementation, or add EditorConfig behavior, JSON interfaces, or long flag aliases.

## Features to Preserve

Preserve all other original formatting and CLI requirements, including deterministic, idempotent output:

- Normalize token, keyword, arithmetic-operator, and loop word-list spacing. Split semicolon-separated simple commands onto separate lines, remove trailing simple-command semicolons, and retain canonical semicolon-and-space separators before same-line compound-command keywords.
- Use one tab per nesting level by default. Preserve nested-block indentation and explicit space indentation. Keep same-line compound statements readable rather than expanding or compacting them solely because a compatibility flag is present.
- Remove leading blank lines and collapse runs of interior blank lines to one. Ordinary formatted output ends with exactly one trailing newline; empty input produces a single newline.
- Preserve comment-only lines and align contiguous inline comments according to the original canonical style. Preserve heredoc body whitespace, quoted content, parameter expansions, here-strings, background commands, and indented escaped-newline continuations. Do not wrap long lines.
- Retain canonical subshell padding removal, brace-group formatting, case-clause layout, and default redirection spacing. Quoted glob-pattern right-hand operands of shell test comparisons must remain quoted, including with `-s`.

Retain the original meanings of the remaining formatting options:

- `-i <uint>` selects indentation: `0` means one tab per nesting level, and a positive value means that many spaces per level.
- `-bn` puts multiline binary operators at the start of indented continuation lines, with escaped preceding newlines. Without it, the operators remain at the ends of the preceding lines.
- `-ci` indents case patterns one level beneath `case`; without it, patterns remain unindented relative to the keyword. This must compose with the selected indentation width.
- `-sr` adds a space after redirection operators.
- `-kp` preserves original column padding instead of recomputing alignment.
- `-fn` puts a function's opening brace on its own line.

Preserve dialect selection through `-ln`: default behavior accepts Bash syntax, explicit `bash` accepts arrays, and `mksh` accepts its coprocess syntax. Explicit `posix` accepts ordinary POSIX-compatible scripts and rejects Bash arrays, process substitution, parameter slicing, and the `function` keyword. Preserve parse errors for incomplete compound commands and unbalanced parentheses, including when either compatibility flag is supplied.

## API Contract

The entry point is `/app/shfmt [flags] [path ...]`, built by `setup.sh`.

With no path arguments, or with a single `-` argument, read standard input and write the canonical program to standard output. In ordinary file-formatting mode, read the supplied file and write its canonical result to standard output without changing the file on disk.

Successful ordinary formatting exits with status `0`. The accepted `-s` and `-mn` options must behave as specified above and must not disable retained formatting options. Successful stderr content is not constrained.

With `-l`, suppress formatted program output. Emit each explicit differing path followed by a newline, in argument order, and return status `1` when any file differs. If all files are already canonical, emit no stdout and return status `0`. Leave file contents unchanged. Stderr content is not constrained for these successful-check and formatting-difference outcomes.

On a parse error, exit with status `1`, emit no formatted output, and write a positioned diagnostic to stderr. Its prefix is `<name>:<line>:<column>:`, with numeric line and column positions; use `<standard input>` as the name for stdin and the input filename for a file. Exact diagnostic wording is not prescribed. A valid command preceding a later parse error must not be emitted. These rules also apply with `-s`, `-mn`, or `-l`.

No new directory-discovery, symlink, in-place-writing, or filesystem-error behavior is required by this change.
