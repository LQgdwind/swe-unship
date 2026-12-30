## Task Description

Retire criteria-based searching from FluxBB’s authenticated Bans administration page at `admin_bans.php`, while retaining the existing sortable, paginated ban browser. Administrators should inspect bans through the listing and its ordering controls rather than search across identity, network, message, or expiry fields.

This is a focused removal of the search surface, not a redesign of ban management. Existing results URLs must remain usable, but retired criteria must no longer affect their contents. Preserve the current behavior that carries selected IP ordering through generated pagination links.

## Requirement Changes

Remove the following controls from the Ban search form:

- Username.
- IP address/IP-ranges.
- Email.
- Message.
- Expire after.
- Expire before.

Remove the search-specific wildcard/asterisk instructions and expiry-search date-format guidance as well. Keep the Ban search section, Order by control, Ascending/Descending direction selector, and Submit search control visible and usable. Submitting the remaining form must open the ordinary results listing, populated when bans exist, without applying criteria filtering.

Previously issued results URLs containing `find_ban` must continue to work. Ignore `form[username]`, `form[ip]`, `form[email]`, `form[message]`, `expire_after`, and `expire_before` as search criteria. This applies to individual parameters, combinations of parameters, and values containing asterisks. Retired criteria must neither restrict the listing nor cause a retirement error.

Remove expiry-search validation from this results boundary. Valid bounds must not exclude permanent bans, and invalid text in either retired expiry parameter must display the ordinary listing rather than “You entered an invalid expire date.” This does not retire expiry validation in the Add/Edit editor.

For the same selected ordering, direction, and page, a legacy criteria URL must display the same complete visible rows in the same order as its criteria-free counterpart. This requirement applies to directly opened later-page URLs as well as the initial results page. Generated pagination links must continue the unfiltered listing under the selected ordering, regardless of whether navigation began with legacy criteria.

## Features to Preserve

Keep the Add ban entry point and its New ban Username field available alongside Ban search. Choosing Add with that username blank must still open Ban advanced settings with Username, IP, Email, Ban message, Expire date, and Save controls. Opening Edit from a result row must still display that ban’s complete username, IP, email, and message values in the corresponding editor fields. Users must be able to leave the editor and return to Bans without saving.

Preserve the editor’s existing visible guidance, independently of the removed search guidance: case-insensitive usernames; IP addresses and ranges, space-separated addresses, and the meaning of a prefilled last-known IP; email addresses and domains and the related Permissions guidance; the message shown to banned users; automatic expiry using `yyyy-mm-dd`, with a blank expiry indicating manual removal; and the warning about multiple users matching an IP range. Search-control removal must not remove similarly named editor fields or their help text.

Retain the default username-ascending listing and its 50-row page size when enough bans exist. Subsequent pages must show the next portions of that ordered listing without omissions or repetition. Returning through a generated earlier-page link must restore that page’s rows.

Keep selectable IP ordering in both directions, using the existing string ordering of displayed IP values rather than introducing numeric IP sorting. In particular, following a generated pagination link from an IP-ascending listing must continue IP order rather than fall back to username order. Retain the existing email and expiry ordering choices as part of the sortable browser.

## API Contract

The public interface remains browser navigation and form submission at `admin_bans.php`; no new endpoint or response format is required.

- Presence of `find_ban` selects the results listing. The retired criteria parameters listed above have no filtering or search-validation effect.
- `order_by` retains the supported values `username`, `ip`, `email`, and `expire`. Its default, including the existing fallback for unsupported values, is `username`.
- `direction` retains `ASC` and `DESC`. A fresh form selects `ASC`; results use `DESC` only when explicitly requested and otherwise use `ASC`.
- `p` continues to select a results page using the existing pagination behavior. An omitted page, a value at or below the first page, or a value beyond the available pages resolves to the first page. Page boundaries are calculated from the unfiltered listing.
- Results retain the existing visible username, email, IP/IP-ranges, expiry, message, creator, and action information. Permanent expiry remains displayed as Never. Edit remains accessible from the displayed row.

These are observable page and navigation requirements. No particular PHP callable, query structure, storage change, unused-handler cleanup, or strategy for retaining or removing obsolete parameters from generated URLs is prescribed. Do not expand this change into new ban-enforcement, registration, permission, or persistence behavior.
