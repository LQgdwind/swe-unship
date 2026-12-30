## Task Description

Make malformed gitignore patterns visible by default while providing applications with an explicit interface for ignoring literal filenames. Update the `ignore` crate’s gitignore-building boundary so that newly constructed builders reject unclosed character classes unless callers explicitly request compatibility parsing. Add a public method for exact root-relative paths that does not require callers to express or escape gitignore syntax.

Keep the change focused on rule construction and integration with existing matchers. It must not introduce a new traversal policy or change existing working-directory resolution APIs.

## Requirement Changes

`GitignoreBuilder::new` must initialize `allow_unclosed_class` to `false`. The strict default also applies when a default builder loads an ignore file. An unclosed character class supplied to `add_line` must return an error without inserting a rule. Building afterward remains supported, and previously accepted rules remain intact.

File loading must report malformed rules through its existing error channel while retaining valid rules both before and after a malformed line. A rejected rule contributes neither a rule to the matcher’s count nor a matching result. Do not turn partial loading into an all-or-nothing operation.

Retire only implicit permissive parsing. Keep the public, chainable `allow_unclosed_class(bool)` option and its compatibility parser. Explicit `true` continues to permit literal fallback for unclosed character classes in basename, root-anchored, whitelist, directory-only, alternation, and file-loaded rules. Their existing anchoring, precedence, directory typing, and ancestor propagation remain unchanged. Explicit `false` selects strict parsing; changing the setting through chained calls remains supported.

Preserve these adjacent boundaries:

- `GlobBuilder` and `OverrideBuilder` retain their existing strict defaults, explicit permissive opt-ins, and matching polarity. Command-line `-g`/`--glob` parsing remains strict; the gitignore default change does not change that interface.
- Valid closed character classes and nested alternations retain their existing matching and nonmatching semantics. Ordinary gitignore rules retain last-applicable-rule precedence and distinct `Ignore` and `Whitelist` results.
- Ignore-file loading continues to strip a first-line UTF-8 byte-order mark. Existing ordinary pattern parsing, escaping, case-sensitivity configuration, and root-relative matching remain within their current API boundaries.
- Leave global and custom-ignore working-directory resolution at its existing API boundary, including existing anchored-rule behavior. This task does not redefine resolution or broaden its traversal guarantees.
- Preserve existing direct-match and parent-match behavior for valid root-level and nested file and directory rules, including the distinction between matching a directory itself and matching only its contents.

## New Requirements

Expose `GitignoreBuilder::add_literal_path(&mut self, path: &str, is_dir: bool) -> Result<&mut Self, Error>`. Each successful call adds one ignore rule anchored to exactly one root-relative UTF-8 path.

Path content is literal. Wildcards, open or closed character-class syntax, brace-alternation syntax, leading `!` and `#`, and trailing spaces must not acquire glob, negation, comment, or whitespace-trimming behavior. Support non-ASCII path components. On Unix, backslashes remain filename content rather than escapes or path separators. Matching must not substitute a syntax-interpreted alternative, remove a leading marker, trim a trailing space, or reinterpret a backslash.

Accept nonempty slash-separated relative components. Reject empty paths, absolute paths, empty components, and components equal to `.` or `..`. Leading, trailing, and repeated slash separators therefore produce errors. Do not silently normalize these invalid forms. A rejected addition leaves the builder unchanged: its rule count is unchanged and existing valid rules remain usable.

Literal addition must work independently of either setting of `allow_unclosed_class`, including for names containing an unmatched opening bracket. Successful calls return the original mutable builder reference, allowing chained additions to affect that same builder.

## API Contract

Keep the existing constructor, `add_line`, `add`, `build`, `matched`, and `matched_path_or_any_parents` interfaces. `add_line` continues to report parsing failures through its existing `Result` return type. `add` continues to return `Option<Error>`, reporting malformed lines while retaining accepted rules. Literal-path validation returns `Err` using the existing crate `Error` type. No particular new error variant or diagnostic wording is required.

A literal rule’s direct match is anchored to its complete path relative to the builder root. It must not gain basename matching, match a relocated occurrence with extra leading components, or directly match descendants merely because the literal path is their prefix. These boundaries apply to both single-component and multicomponent paths. A path outside the literal rule’s exact scope returns `Match::None` unless another applicable rule matches it.

With `is_dir=true`, the exact path matches as a directory but not as a same-named file. Descendants are ignored through `matched_path_or_any_parents`, not through direct descendant matching. With `is_dir=false`, direct matching accepts the exact path as either a file or a directory, still without directly matching descendants.

Literal rules participate in the same insertion-order precedence as ordinary rules. A later applicable whitelist overrides an earlier literal ignore; a later literal ignore overrides an earlier applicable whitelist. Matching retains `Match<&Glob>` results with `Ignore`, `Whitelist`, or `None` as appropriate, rather than introducing a separate literal-matching result or error channel.

Preserve the inherited parent-matching root constraint and its existing out-of-root panic boundary, including the diagnostic `path is expected to be under the root`. The new API must not change the existing distinction between direct matching and checking a path’s ancestors.
