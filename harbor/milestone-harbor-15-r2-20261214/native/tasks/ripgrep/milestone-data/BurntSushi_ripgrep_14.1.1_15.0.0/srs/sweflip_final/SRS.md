## Task Description

Provide checked byte-based path construction in `globset`, with support for UTF-8 path buffers that optionally end in a C-style NUL terminator. Update `Candidate` in `crates/globset/src/lib.rs` so callers can choose between a checked constructor that panics on malformed UTF-8 and a new fallible constructor that returns validation errors.

This is a constructor-local change. Byte buffers must no longer be interpreted as opaque bytes at `Candidate::from_bytes`, but native paths must remain supported through `Candidate::new`. Preserve the existing matching machinery and unrelated workspace behavior.

## Requirement Changes

Change `Candidate::from_bytes` while retaining its public generic signature, input lifetime, and `Candidate<'a>` return type. It must remove exactly one final zero byte, if present, validate the entire remaining slice as UTF-8, and construct a candidate only when validation succeeds. Malformed UTF-8 must cause a panic; no particular panic message is required.

The validation boundary includes directory components as well as the filename. An interior NUL does not end validation or hide malformed bytes later in the buffer. Do not replace malformed sequences with replacement characters or otherwise decode lossily.

Keep these preservation boundaries explicit:

- `Candidate::new` remains the native-path route. On Unix, it must continue accepting native filenames containing malformed UTF-8, and a terminal NUL supplied through native-path construction remains literal path content. Neither checked validation nor terminator removal applies to this constructor.
- Valid, unterminated UTF-8 retains its existing matching behavior, including non-ASCII paths, exact-literal matches, and rejection of different literals or extensions.
- Existing case-insensitive matching remains available. With `literal_separator(true)`, a wildcard restricted to a filename must still reject a candidate requiring it to cross a directory separator. These options continue working with both native-path and byte-based candidates.
- Preserve glob-set matching, empty and default-empty sets, escaping, search-state clearing between calls, and the existing compact `GlobSetBuilder` debug representation. Matching indices remain complete, deduplicated, and ordered by pattern insertion index; output-buffer matching clears prior contents.
- Preserve the existing ignore APIs, including root containment enforcement, root-relative and nested file/directory matching, parent-directory ignore propagation, and leading byte-order-mark handling in ignore files. Preserve the existing matcher APIs for finding, iteration, captures, replacement, callback short-circuiting, fallible callbacks, and matchers without capture support.

Do not introduce a new separator-normalization policy, change glob syntax, or broaden this work into unrelated matching or command-line changes.

## New Requirements

Add a recoverable checked constructor, `Candidate::try_from_bytes`, with the same lifetime and generic `AsRef<[u8]>` input conventions as `from_bytes`. It must support borrowed byte slices, borrowed vectors, and other conforming input types, including unsized inputs permitted by the signature.

Both byte constructors must expose identical normalization and successful matching semantics:

- Remove exactly one trailing NUL, not every trailing NUL. Any additional NUL remains literal content.
- Preserve interior NULs. They remain available for literal matching and occupy their existing wildcard positions rather than disappearing or truncating the path.
- Accept empty input and valid non-ASCII UTF-8. A record consisting solely of a NUL terminator becomes an empty candidate, matching the empty glob rather than a literal-NUL glob.
- A valid path with one terminator has the same matching behavior as its unterminated counterpart. The removed terminator must not affect literal identity, extension recognition, glob-set results, or wildcard width.
- After normalization and validation, retain existing candidate preparation and matching behavior.

For malformed UTF-8, `try_from_bytes` must return a recoverable error rather than panic. This includes invalid sequences in any path component, malformed input followed by a terminator, and incomplete multibyte sequences. Successful construction must return usable candidates, not merely provide an error-checking interface.

## API Contract

On `Candidate<'a>`, retain `pub fn from_bytes<P: AsRef<[u8]> + ?Sized>(path: &'a P) -> Candidate<'a>` and add `pub fn try_from_bytes<P: AsRef<[u8]> + ?Sized>(path: &'a P) -> Result<Candidate<'a>, std::str::Utf8Error>`.

For both methods, the contractual order is exactly-one terminal-NUL removal, whole-remainder UTF-8 validation, then existing candidate preparation. `from_bytes` returns the prepared candidate or panics on validation failure. `try_from_bytes` returns `Ok(candidate)` on success and `Err(std::str::Utf8Error)` on validation failure. The error's `valid_up_to()` and `error_len()` must equal those produced by `std::str::from_utf8` on the remainder after terminator removal.

Retain `Candidate::new<P: AsRef<Path> + ?Sized>(path: &'a P) -> Candidate<'a>` with its existing native-path semantics. No allocation, zero-copy, or performance guarantee is added by this task.
