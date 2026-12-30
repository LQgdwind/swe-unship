## Task Description

Retire GoAWK’s command-line `-c` Unicode chars-mode opt-in. The CLI must use its existing byte-oriented string measurements and indexing; scripts requesting the retired option must fail as invalid usage rather than execute silently with different semantics.

Make this a focused CLI change while preserving ordinary AWK execution, Unicode text transport, CSV/TSV processing, and argument-consumption boundaries. The public interface is the self-contained `goawk` executable at `/app/goawk`. This task imposes no change or preservation requirement on embedded Go interpreter APIs, reusable interpreter state, private helpers, or source layout.

## Requirement Changes

When normal command-line option parsing encounters the exact option `-c`, reject the invocation with a nonzero process exit status, exactly empty stdout, and a nonempty stderr diagnostic containing `-c`. The diagnostic’s wording is otherwise unrestricted. Accepting and ignoring the option is not permitted.

Rejection must precede observable output or file writes by the supplied AWK program, including output and redirection in `BEGIN` blocks. This requirement concerns observable effects, not unobservable internal work.

Apply rejection throughout the normal option region, including after another valid option. Argument consumption and option termination remain authoritative: a separated `-F` must consume its next argument as the separator even when that argument is spelled `-c`. Once the inline program has been consumed, a positional input filename spelled `-c` remains a filename. This also applies when `--` precedes the program.

The CLI opt-in is removed as a whole; successful character-oriented execution through `-c` must not remain. Unicode input and output are still supported. Ordinary supported programs retain their byte-oriented behavior.

## Features to Preserve

Preserve these retirement-adjacent behaviors without `-c`:

- `length(s)` counts bytes, including for multibyte UTF-8 text. Both bare `length` and `length()` measure the current record in bytes. `index` returns a one-based byte position, or zero when the substring is absent. Successful `match` returns a one-based byte position and sets `RSTART` to that position and `RLENGTH` to the matched byte count. An unsuccessful match returns zero and resets `RSTART` to zero and `RLENGTH` to -1, including after a successful match.
- Both forms of `substr` use one-based byte-indexed starting positions. The two-argument form returns the suffix; the three-argument form uses a byte-counted length. Excessive lengths are clamped to the remaining string, and starts past the end return an empty string. Extracted strings may contain incomplete UTF-8 sequences; output must retain those bytes without repairing them. This task introduces no additional exact-result requirements for nonpositive starts or negative lengths.
- Ordinary ASCII numeric and string `%c` formatting remains supported. String `%c` selects the first byte even when the string starts with a multibyte UTF-8 character. `%s` transports Unicode text intact. No additional out-of-range numeric `%c` conversion or modulo-wrapping requirement is introduced.
- Joined and separated `-F` and `-v` forms remain supported. Assignment values receive string-literal escape processing, including escaped tabs. A separator argument spelled `-c` retains regular-expression separator handling rather than being rejected as an option.
- CSV headers remain available through `-H` and the `header` input-mode option. Preserve literal named access through `@"name"`, computed access through `@(expr)`, and the `FIELDS` column-number-to-name mapping. Header access remains associated with CSV/TSV input mode; `-H` without an input mode is invalid.
- CSV/TSV input retains quoted fields, embedded separators and newlines, doubled quotes, configured separators, and comment-line handling. These input modes ignore ordinary `FS` and `RS` settings. CSV input retains the two-argument `split` override, while three-argument `split` continues to use its explicit separator independently of input mode. No TSV-specific two-argument `split` override is required by this task.
- CSV/TSV output retains configured separators, quoting of fields containing separators, quotes, or newlines, doubled interior quotes, and rebuilding of `$0` in the selected output format after field assignment. `print` with arguments uses the selected format rather than `OFS` and `ORS`. `printf` remains independent of CSV/TSV encoding and preserves its ordinary formatted bytes.

Retain existing supported AWK language behavior outside the removed opt-in: record and field handling, negative field indexes, field rebuilding, numeric/string coercion, operators and precedence, control flow, associative arrays, user functions, built-ins, formatting, environment access, file sequencing, redirection, pipes, and `getline`. Preserve `BEGIN`/action/`END` ordering, program-selected exit statuses, and `END` execution following `exit`. A `BEGIN`-only program must not consume input. Ordinary pre/post increment semantics remain supported without imposing a particular side-effect ordering across separate print arguments.

## API Contract

The CLI remains `goawk [options] 'program' [file ...]`. For inline programs, the first non-option argument is the program; subsequent arguments are input files or supported assignments. `--` ends option parsing. No input files, or a positional filename of `-`, selects stdin. Files and explicit stdin entries are processed in argument order, including when a file is named `-c`. Bare variable assignments among files take effect when reached, in order, with assignment escape processing.

The default field separator remains whitespace splitting. `-F` sets `FS`; repeatable `-v` assignments set variables before program execution. Retain `-i` and `-o` CSV/TSV modes, including `--csv` as an alias for CSV input. CSV defaults to comma separation and TSV to tab separation; retain the supported `separator`, `comment`, and `header` input options and `separator` output option.

Successful ordinary invocations retain their existing stdout and exit-status behavior, without a new empty-stderr guarantee. Unknown options, missing arguments for `-F`, `-v`, `-i`, or `-o`, and malformed joined or separated `-v` assignments return nonzero, produce no stdout, and emit a nonempty stderr diagnostic. Missing input files retain nonzero status, no stdout, and a diagnostic identifying the file. Syntax errors return nonzero, produce no stdout, and emit a stderr diagnostic identifying the offending one-based line. Division by zero remains fatal with a nonzero exit status and a diagnostic containing `division by zero`.

Keep the offline Go build interface: `setup.sh` must build the self-contained executable to `/app/goawk` without downloading dependencies. AWK programs must execute within GoAWK, not through an external AWK interpreter. Commands explicitly requested by AWK through `system` or pipes remain supported.
