## Task Description

Make malformed gitignore rules visible by default while giving library users an explicit way to ignore literal filenames. Update `GitignoreBuilder` in `crates/ignore/src/gitignore.rs` to use strict unclosed-character-class parsing by default, and add a public basename-only insertion API that treats filename characters as data rather than gitignore syntax.

This is a narrow default migration, not removal of the underlying permissive parser. Applications must still be able to request compatibility explicitly. Keep ordinary glob parsing, matcher configuration, and existing matching interfaces intact. No CLI flag is added.

## Requirement Changes

New `GitignoreBuilder` instances must default to `allow_unclosed_class(false)`. Unconfigured source-line parsing must have the same outcomes and errors as explicitly configured strict parsing. Reject unclosed character classes in ordinary rules, negated rules, directory-qualified rules, and alternation branches, including when case-insensitive matching is enabled. A malformed alternation must not install its valid branches independently.

A rejected `add_line` call must insert nothing. Existing rules, their precedence, and ignore/whitelist counts remain unchanged, and subsequent valid insertions must still work. Rejecting a malformed whitelist must leave an earlier applicable ignore effective.

Ignore-file ingestion must retain partial-success behavior: report malformed lines while installing valid rules both before and after them. Parsing failures must remain distinguishable from I/O failures and carry the source path and one-based line number. Consequently, an unclosed-class rule loaded without explicit compatibility configuration no longer hides a literal filename merely through the former fallback.

Preserve these adjacent boundaries:

- `allow_unclosed_class(true)` remains functional for direct rules, negation, directory qualification, alternation, case-insensitive matching, and file ingestion. Turning it off affects later insertions without invalidating previously installed rules.
- `GlobBuilder` and `OverrideBuilder` remain strict by default, retain their permissive opt-ins, and reject subsequent unclosed-class patterns after switching back to strict mode. Preserve override matching semantics, including whitelist results for ordinary positive overrides.
- Ordinary closed character classes and nested alternations retain their matching semantics. Unclosed alternations and unmatched closing braces remain errors. Literal insertion must not replace ordinary glob parsing.
- Ordinary negation retains later-rule precedence. Directory-only rules distinguish files from directories. Matching remains case-sensitive by default, with existing case-insensitive configuration and nonmatching boundaries preserved.
- Ignore-file ingestion continues to skip a UTF-8 BOM at the beginning of the first line.
- Preserve root-relative direct and parent matching for files and directories. Unanchored basename patterns can match at nested depths; root-anchored patterns remain root-specific. Patterns requiring an intervening directory do not match root entries. Directory-only patterns do not match files. Patterns for directory contents do not match the directory itself, while matching descendants can inherit an applicable ancestor match.

## New Requirements

Add `GitignoreBuilder::add_literal_name(&mut self, name: &str) -> Result<&mut Self, Error>`. Each successful call inserts one ordinary ignore rule matching exactly the supplied whole basename, at the root or any nested depth. It must not match a different basename merely containing that name as a prefix, suffix, or substring.

Treat wildcard characters, question marks, brackets, braces, leading negation or comment markers, and surrounding spaces as literal filename data. Complete class-like and alternation-like names must match their entire spelling, not their members or alternatives. Leading markers must not create whitelists or comments, and spaces must not be trimmed. Names resembling unclosed classes are valid literal input even under strict parsing. Literal insertion must not change the parsing mode used by later `add_line` calls.

Literal rules apply to both files and directories. `matched` checks the candidate itself; it does not implicitly match a differently named descendant solely because an ancestor has the literal basename. `matched_path_or_any_parents` must support that ancestor inheritance without matching unrelated siblings. These semantics do not require the named entries to exist on disk.

Use the case configuration active at insertion time. A later switch to case-insensitive matching must not retroactively change an earlier case-sensitive literal rule. Literal ignores and ordinary whitelists share insertion-order precedence: a later whitelist overrides a literal ignore, and a later literal ignore overrides an earlier whitelist.

Reject empty input, `.` and `..`, either forward slash or backslash anywhere in the name, and embedded NUL, CR, or LF. Rejection must leave matcher length, ignore/whitelist counts, and all existing matching behavior unchanged.

Update public API documentation to explain the strict default, explicit compatibility toggle, literal-name semantics, and rejected inputs. Describe the new method as accepting one basename, not a relative path or gitignore source line.

## API Contract

Keep existing public method signatures and return types unchanged. `GitignoreBuilder::new<P: AsRef<Path>>(root: P)` retains its root-relative matching boundary. `add_line(from: Option<PathBuf>, line: &str)` returns `Result<&mut GitignoreBuilder, Error>`; strict parse failures retain `Error::Glob`, including the original source pattern and the existing strict-parser error text.

`add<P: AsRef<Path>>(&mut self, path: P) -> Option<Error>` continues to return `None` when ingestion has no errors and the existing error representation otherwise. A single malformed-line error retains `Error::WithPath` wrapping `Error::WithLineNumber` wrapping `Error::Glob`; preserve existing partial-error aggregation.

`allow_unclosed_class(&mut self, yes: bool) -> &mut GitignoreBuilder` remains chainable. `case_insensitive` retains its existing result type and per-insertion behavior. Successful `add_literal_name` calls return the same mutable builder for chaining; invalid input returns `Err` without mutation. No particular validation message or new error variant is required.

`build` continues to return `Result<Gitignore, Error>`. Matching APIs retain `Match<&Glob>` results and their `None`, `Ignore`, and `Whitelist` distinctions. Preserve the existing outside-root panic boundary of `matched_path_or_any_parents`, including the message `path is expected to be under the root`; do not expand it into new restrictions on `matched`. No other parser capability or public method is retired.
