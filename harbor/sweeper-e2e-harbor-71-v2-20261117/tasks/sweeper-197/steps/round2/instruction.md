## Task Description

Simplify XBackBone’s authenticated Home page into a predictable newest-first media feed. Retire user-configurable filename search and ordering from `/home` in both list and gallery presentations. Existing bookmarked URLs must continue to display Home, but their retired browsing parameters must no longer filter or reorder media.

This is a focused removal of browsing functionality, not a redesign of uploads or media presentation. Preserve successful authenticated web uploads, their visible persistence on Home, the existing list/gallery switch, and the adjacent metadata display described below.

## Requirement Changes

Remove the filename-search form, the “Order by…” menu, and the ordering-direction control from Home. Neither list nor gallery presentation may offer these controls, including after navigation through an old bookmark, a presentation change, or a reload.

Home must use its existing upload-time ordering in descending order: newest uploads appear first. Filename and numeric file size must no longer determine the feed’s ordering, and users must no longer be able to reverse chronology through Home’s browsing options.

Treat the Home query parameters `search`, `sort`, and `order` as ineffective browsing parameters:

- A filename search that would previously match only some media must not narrow the feed.
- A search that would previously match no filenames must not hide otherwise visible media or produce a search-induced empty-result state.
- Filename, size, and time ordering requests must leave media in the same newest-first order as the corresponding Home feed without the retired parameters.
- The parameters must be ineffective independently as well as together. Omitting `order` must not activate a default-direction filename or size sort, and providing `order` without `sort` must not reverse the feed.
- Combining a search with an ordering key and direction must not restore any part of the retired functionality.

These requirements apply in both presentations and remain true after reload. Removing the controls alone is insufficient: old URLs must also cease affecting displayed membership and ordering.

## Features to Preserve

Keep the existing authenticated entry workflow and styled product pages. Successful login must still lead to authenticated navigation with Home and Upload available. Home must render as the media dashboard, and the Upload page must retain its styled Dropzone file-upload interface.

Authenticated uploads through the existing Upload page’s native file input and normal Dropzone workflow must continue to persist successfully. A successfully uploaded file must appear on Home with its original filename; a completed preview alone is not a substitute for visible persistence in the media listing. Do not reintroduce a failure in which the upload appears to proceed but no media entry appears on Home.

Preserve the following adjacent presentation behavior:

- Newly uploaded media appears newest first on parameter-free Home, with membership and relative upload-time order unchanged after reload.
- List presentation retains each uploaded file’s original filename, complete numeric file-size value with its unit, and full displayed upload timestamp at seconds precision. Preserve the existing owner display where the list presents it, including the signed-in owner’s name for their uploads in the administrative list. Do not expand owner visibility to presentations or roles that do not currently show it.
- Reloading list presentation leaves the displayed metadata unchanged. Retiring size-based ordering must not remove or truncate the visible size information.
- The existing account-menu switch still changes list to gallery and back. Uploaded media remains visible after each switch and after reloading either presentation.
- Gallery retains the original filename and complete file-size value with unit. Its minute-precision timestamp agrees with the same upload’s list timestamp. Returning to list restores the unchanged seconds-precision timestamp.

Keep these preservation boundaries focused on the existing upload and Home workflows. This task does not add new authentication features, upload-error behavior, or cross-login presentation-persistence guarantees.

## API Contract

The public contract is browser-visible behavior on authenticated Home and the existing Upload workflow. No particular PHP signature, repository method, storage representation, or inactive handler must be retained or removed to satisfy this change.

For `/home`, the fixed ordering is descending upload time. For an otherwise equivalent Home navigation, adding `search`, `sort`, or `order` must leave displayed media membership, relative ordering, and selected presentation unchanged. This includes the existing `sort` values `name`, `size`, and `time`, and the directions `ASC` and `DESC`, whether supplied alone or in combination. Reloading those URLs must preserve the same result.

Legacy browsing URLs must render the Home dashboard in the selected presentation rather than an application-error page. The browser may retain the ineffective parameters or navigate to a canonical URL without them; no particular redirect or URL-rewriting behavior is required. Ignoring these parameters does not require showing media outside the corresponding feed’s existing visibility boundary or disabling unrelated filtering capabilities.

The existing `/home/switchView` interaction must continue to toggle presentation and return to Home without reactivating search or ordering. The existing `/upload` page and its authenticated web-upload submission remain available. This change introduces no new response payload, status-code contract, or error type for those unchanged upload interfaces.
