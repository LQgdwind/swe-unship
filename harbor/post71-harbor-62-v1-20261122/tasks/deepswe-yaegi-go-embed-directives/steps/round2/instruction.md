## Task Description

Establish a scalar-only asset-embedding boundary in Yaegi. Continue supporting `//go:embed` directives that populate package-level `string` and `[]byte` variables, but retire directive-based population of `embed.FS` variables.

For file-based evaluation through `Interpreter.EvalPath`, a source containing an `embed.FS` directive target must return a non-nil error before the affected source’s interpreted `init` or `main` functions execute. Preserve scalar content handling, resource selection, declaration association, and initialization timing. This changes the supported directive targets; it does not remove embedding altogether or restrict ordinary runtime file access.

## Requirement Changes

Reject package-level `//go:embed` declarations whose target type is `embed.FS`. The restriction is based on target type identity rather than spelling: an aliased import of `embed` or a Go type alias for `embed.FS` must not bypass rejection.

The rejection applies to standalone declarations and declarations inside grouped `var (...)` blocks. It applies whether the directive selects an individual file, glob-selected resources, or a recursive directory tree, and whether patterns appear together on one directive line or are combined across consecutive directive lines. Existing matching resources do not make a filesystem target acceptable.

A source containing valid scalar embedding alongside a separate filesystem-target directive must still be rejected. Neither its interpreted `init` functions nor its `main` function may execute. Silently ignoring the unsupported directive, returning success with an empty filesystem, or allowing execution with a populated filesystem does not satisfy this requirement.

The directive-produced virtual-filesystem capability is retired as a whole. Its former resource-access interfaces need not remain available through a directive-populated filesystem variable. This contract neither requires nor prohibits deleting host-side filesystem types, constructors, helpers, fields, or unused imports; their presence and internal arrangement are not requirements.

## Features to Preserve

Keep scalar embedding operational through file-based evaluation:

- A `string` target receives the selected file’s exact contents, including whitespace, newlines, multiline content, empty content, NUL bytes, and byte sequences that are not valid UTF-8. Do not normalize, trim, or replace resource bytes. Embedded strings remain usable from interpreted functions.
- A `[]byte` target receives the selected file’s exact binary contents. Its length and element values must reflect the resource, including NUL and non-text bytes.
- Directives remain associated with the appropriate variable in standalone and grouped declarations. Multiple scalar embedded variables may coexist in one source file alongside ordinary initialized variables.
- Both string and byte-slice embedded values must be available to interpreted `init` functions and remain available when `main` runs. Standard variable initialization must not overwrite those values with zero values. Preserve the existing ordering in which `init` functions execute before `main`.

Preserve scalar pattern selection rather than limiting embedding to literal filenames. Directive lines accept space-separated patterns using `path.Match` syntax, including wildcard, question-mark, and bracket-class matching. Consecutive directive lines associated with one variable combine their selections. Overlapping selections of the same file are deduplicated: cardinality is determined by distinct selected files, not by matching patterns or directive lines. A glob selecting exactly one file must succeed without including unrelated resources.

Directory patterns continue selecting their recursive resource tree for scalar embedding, subject to the single-file cardinality requirement. By default, selection excludes files and directories whose names begin with `.` or `_`, including the contents of excluded directory subtrees. The `all:` prefix includes those resources, including resources nested beneath such directories. Inclusion does not relax scalar cardinality: included hidden resources contribute to the distinct-file total.

Every individual pattern matching no files must produce an evaluation error, even if another pattern on the same directive line or a consecutive directive line matches successfully. A combined scalar selection containing multiple distinct files must also produce an evaluation error. These rules apply to both `string` and `[]byte` targets.

Resolve scalar resources relative to the evaluated source file’s directory using `Options.SourcecodeFilesystem`. A resource beside that source must take precedence over a conflicting resource at the filesystem root when the directive names a relative resource.

Preserve ordinary standalone and grouped variable declarations, including declarations without embedding. Retain the existing interpreter behavior for array and map composite literals, channels, functions, and slice expressions. These adjacent compatibility boundaries do not create a new whole-module compatibility guarantee. Ordinary interpreted `os.ReadFile` access to an existing runtime file must continue to work independently of the configured source filesystem and without requiring an `embed` import.

## API Contract

Keep `func (interp *Interpreter) EvalPath(path string) (reflect.Value, error)` unchanged, including its existing result-value semantics. This task introduces no particular requirement for the returned `reflect.Value` when evaluation fails.

The embedding contract applies when `path` identifies a Go source file in an explicitly configured `Options.SourcecodeFilesystem`, including an in-memory `fs.FS`, with standard-library symbols registered through `Use(stdlib.Symbols)`. Existing explicit configuration through `Options.GoPath` and output routing through `Options.Stdout` must continue to work. No new configuration option or default is introduced.

Unsupported filesystem directive targets, unmatched scalar patterns, and invalid scalar match cardinality must be reported through a non-nil returned `error`. No exact diagnostic text, concrete error type, or particular compilation or evaluation phase is required. A filesystem target with no matching resources must also return an error; pattern resolution need not precede target rejection.

Rejection must precede execution of the affected source’s interpreted `init` and `main` functions, but transactional rollback of interpreter state is not required. This task adds no embedding guarantees for package-import or directory-evaluation paths. `Options.SourcecodeFilesystem` remains the filesystem for loading source and resolving embedded resources, not a replacement for the filesystem accessed by running interpreted code.
