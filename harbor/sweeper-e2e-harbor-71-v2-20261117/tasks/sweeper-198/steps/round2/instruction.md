## Task Description

Retire text searching from the signed-in YOURLS short-link list at `/admin/` and `/admin/index.php`. This screen should remain a browsing and click-filtering interface: users can apply click thresholds, choose ordering, change the number of displayed rows, and navigate between pages, but can no longer narrow links by text.

The change covers the ordinary list’s filter form, displayed rows, list summary, and generated navigation URLs. It must preserve the existing empty-click-threshold behavior: leaving the threshold empty must not hide zero-click links.

## Requirement Changes

Remove the **Search for** text input and **Search in** selector from the list filter form. Keep the existing visible **Search** submit button so users can apply the remaining controls. Its label is not part of the retired capability.

Treat `search`, `search_in`, `search_protocol`, and `search_slashes` as ignored legacy parameters on both ordinary list routes. Requests containing these parameters must still render the admin list normally. With the same remaining controls, they must produce the same eligible link membership as a request without those parameters. This applies to ordinary text, field-scoped text, split-text representations, and asterisk-containing searches. Removing the controls alone is insufficient; legacy URLs must no longer activate text selection.

When legacy search parameters accompany a click threshold, text matching must not intersect with click eligibility. Include every link admitted by the retained threshold, whether or not its keyword or original URL matches the retired search text, and continue excluding links that fail the threshold.

Do not display the former **Searching for … in …** sentence. The list summary must report the complete eligible URL count and, when applicable under a retained filter, the click total for that eligible set rather than a former text-search subset. Keep the list summary distinct from the overall tracking summary.

Pagination must cover the full set admitted by the remaining active controls, including links formerly excluded by text search. Newly generated page links must omit all four retired parameter keys. Submitting the remaining filter form from a legacy search URL must also omit those keys while applying the chosen retained controls. Immediate redirection or cleanup of the initially requested URL is not required.

## Features to Preserve

Preserve the existing click-filter controls and their observable selection behavior:

- An empty `click_limit` means no active click restriction and continues to admit zero-click as well as clicked links, subject to other active controls.
- Explicit **more** and **less** thresholds remain effective. Their comparisons are strict: eligible click counts are greater than or less than the threshold, respectively, not equal to it.
- A positive less-than threshold continues to admit eligible zero-click links while excluding links whose click counts do not qualify. A more-than threshold continues to exclude zero-click links when they do not qualify.

Retain **Sort by**, **Sort order**, and **Number of rows to show**. In particular, **Clicks** with **Descending** ordering must place a uniquely highest-click link first. A one-row limit must display only one link data row, and the selected sort field, direction, and row limit must remain reflected in the controls after submission. **Short URL** with **Ascending** ordering must continue to support ordered browsing and pagination. No new tie-breaking rule is required for equal click counts.

Preserve working ordinary pagination, including visible page selection, movement to the appropriate different row on a subsequent page, and accurate complete numeric displayed ranges and totals. Page size limits displayed rows, not the eligible-set total.

Keep the visible **Clear** control. Activating it from a click-filtered view must return directly to the ordinary list, remove the active click restriction from the resulting URL, and restore ordinary-list membership within normal pagination.

## API Contract

The affected interface is the authenticated HTML admin list at `/admin/` and `/admin/index.php`, including equivalent query-driven navigation and form submissions. Both routes must honor the same retirement contract. Legacy search parameters must not cause a retired-feature error or prevent normal rendering; no new error message or HTTP status is introduced.

Retained query controls include `click_filter` with `more` and `less`, `click_limit`, `sort_by`, `sort_order`, `perpage`, and `page`. Required ordering choices include `clicks` and `keyword`, with `desc` and `asc` directions. Preserve existing threshold validation and conversion boundaries rather than introducing new coercion rules. Additional existing selector choices are not forbidden.

Generated pagination URLs and submitted form URLs must contain none of `search`, `search_in`, `search_protocol`, or `search_slashes`, even when the incoming URL contains nonempty values for all four. No exact query-parameter ordering is required. There is no new requirement to show a filtered click total when no retained filter is active.

This is an observable list-interface change, not a requirement to retain or remove particular internal PHP methods, JavaScript functions, hooks, or unused code. Bookmarklet creation and other routes are outside the text-search retirement boundary. Do not broaden this task into changes to editing, deletion, sharing, statistics, or storage behavior.
