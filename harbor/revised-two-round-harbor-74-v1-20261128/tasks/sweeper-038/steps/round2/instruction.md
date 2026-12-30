## Task Description

Complete Dufs’s deferred anonymous read-only permission repair and simplify its browser interface into a browse-and-read portal by retiring directory name search, including search reached through bookmarked URLs.

The supplied first-round completion enforces anonymous path scopes and credential validation, correctly reports whether named-user authentication is available, and retains browsing and search. It deliberately treats permitted read-only paths as writable when only anonymous access rules are configured. In this second round, restore enforcement of those declared read-only permissions. Anonymous readers must not upload, modify, or delete files even when global settings enable write operations.

Separately, retire the browser directory index’s search controls, the filtering effect of its `q` parameter, and search-specific presentation. Keep directory navigation, file reading, previews, download links, and sorting. The permission repair and search retirement are distinct requirements; neither substitutes for the other.

Relevant production surfaces include `src/auth.rs`, directory-index handling in `src/server.rs`, `assets/index.html`, and `assets/index.js`. The required outcome is defined by observable behavior, not a prescribed internal structure.

## Requirement Changes

Restore anonymous-only read-only enforcement that was deferred from round one. Honor the declared permission on each permitted path instead of treating read-only permission as writable. Keep anonymous path scopes intact, and make permission metadata and the existing browser affordances reflect the restored read-only result. In particular, an explicit anonymous read-only rule such as `@/:ro` must prevent successful anonymous uploads and file creation despite globally enabled uploads. Ordinary upload and file/folder creation controls must be unavailable in that read-only directory session.

Remove the visible directory-search text field and search-submission form from loaded directory indexes, both at ordinary directory URLs and at legacy URLs containing `q`. The former clear-and-submit search workflow must no longer be offered. Do not replace it with a renamed search, filter, or equivalent query-editing control.

On an otherwise ordinary browser directory-index URL, `q` must be inert with respect to listing membership:

- Display the same complete permitted filename set as the corresponding URL without `q`, rather than a matching subset or recursive search results.
- Nonempty queries must not filter entries, regardless of their alphabetic case.
- A query matching no filenames must not empty a populated directory or cause the search-specific message `No results` to appear.
- Directly reopening or reloading a legacy search URL must not restore search controls, editable search state, or filtered membership.

Column sorting must remain usable on legacy `q` URLs and operate on the complete permitted listing, never the former search subset. Retaining or removing `q` from the address bar is acceptable; no redirect or query-string canonicalization is required.

The search retirement is limited to the browser directory-index experience. It does not require removing command-line options, internal callable signatures, serialization representations, or inactive handlers, and does not expand to unrelated response formats or server capabilities.

## Features to Preserve

Preserve the first-round access-control repairs: anonymous path scopes, credential validation and rejection, named-user permissions, and correct reporting of named-user authentication availability. Operation without access rules must remain unrestricted. Restoring anonymous-only read-only enforcement must not make every anonymous configuration read-only or alter existing named-user permissions.

Keep the styled browser directory interface functional, including readable directory rows, filenames, breadcrumbs, previews, and navigation. Anonymous users must still be able to browse and read files they are permitted to access. Removing search must neither grant additional access nor prevent ordinary permitted browsing and reading.

Preserve these adjacent workflows:

- An existing text file’s `View file` link opens its preview in a new tab and exposes the readable text in the `Editor` text area. In the restored read-only session, retain the read-only viewing affordance rather than the first-round writable preview action. This task does not require a particular readonly attribute or Save control.
- `Root` navigation from the preview returns to the root directory URL and its complete permitted listing.
- On an ordinary unsorted directory index, the first `Name` click requests descending filename order; the next requests ascending order. Membership remains unchanged. Preserve the existing filename comparison semantics.
- The first `Size` click on an ordinary unsorted directory index orders files by descending numeric size, not textual size labels, without changing membership.
- File download affordances remain available in directory rows and the preview toolbar. When folder archives are enabled, the directory archive affordance remains available, including after preview and Root navigation.

## API Contract

The changed browser interface is directory-index navigation. Opening a directory with `q` must produce the ordinary permitted listing without a visible search interface. The parameter must not introduce a search error, a search-specific empty state, or additional access. “Complete” means the entries exposed by the corresponding ordinary listing under the same permissions and visibility settings, not every filesystem entry.

Existing sorting links retain their public query options: `sort=name` for Name, `sort=size` for Size, and `order=desc` or `order=asc` for direction. The Name descending/ascending toggle must work on both ordinary and legacy `q` URLs while retaining complete membership. Existing column-sorting behavior outside the retired filtering composition remains unchanged.

For anonymous-only read-only access rules, write attempts must be rejected without creating, modifying, or deleting the protected files. Permission metadata and the browser controls must agree with that access result. Preserve existing permission-rejection semantics; do not merely hide controls while leaving the protected operations authorized.

In the anonymous browsing interface, each `Download file` link must retain browser download semantics and advertise the corresponding same-origin raw-file path without a query string. The preview toolbar must advertise the same raw-file target rather than the preview URL. When enabled, `Download folder as a .zip file` must retain browser download semantics and target the current directory path with an empty-valued `zip` query flag, conventionally `?zip`. These requirements preserve affordance availability and advertised targets; they do not add a guarantee about completed download artifacts or archive contents.

No new public function signatures, return types, or error types are introduced. Existing reading, navigation, authentication, and permission-rejection interfaces retain their semantics apart from restoring the explicitly deferred read-only enforcement.
