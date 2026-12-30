## Task Description

EZ-Page definitions are moving to a deployment-managed content process. Retire definition authoring from Zen Cart’s authenticated EZ-Pages administration screen while retaining its list, inspection summary, display-order selector, and operational status switches.

The screen must no longer provide a create, edit, or delete workflow. This is not the removal of EZ-Pages itself: existing records and their content remain available for inspection. Status-square operations are the intentional exception to read-only definitions and must continue working without the retired editor.

The scope is the administration interface reached through `/admin/ezpages.php` and generated `/admin/index.php?cmd=ezpages` URLs. Preserve the existing successful Header-status operation and avoid unrelated changes to administration, storefront behavior, request sanitization, database infrastructure, or editor plugins.

## Requirement Changes

Remove definition-management entry points and their user-facing workflows:

- The ordinary list must not expose **New Page**, and must not offer an **Insert** form.
- Existing rows must not expose **Edit**. Selecting a record must still show its inspection summary, but that summary must not offer **Edit** or **Delete**.
- Remove the full definition editor and its **Update** workflow. This includes authoring page titles, HTML Content, Internal Link URL, External Link URL, Header/Sidebox/Footer/Mobile/TOC placement-order numbers, and chapter. Do not introduce replacement authoring controls elsewhere on this screen.
- Remove the selected-page deletion-confirmation workflow, including its question and confirmation control. Retiring this capability must not delete existing definitions.

Former authoring entry URLs must now display or redirect to the ordinary EZ-Pages list. This applies to `action=new` without an identity, `action=new` with an existing `ezID`, and `action=delete` with an existing `ezID`. These visits must not expose an Insert or Update form, editable definition fields, or a deletion confirmation. A redirect is acceptable; no exact canonical destination URL is required.

Ordinary list reloads and merely visiting any of these retired entry URLs must leave existing records present and their visible definitions unchanged. Preserve the title, HTML-content preview, internal and external link summaries, chapter, and displayed placement-order numbers. The resulting screen must be a usable list, not a blank or fatal error page.

## Features to Preserve

The authenticated EZ-Pages list must continue to display existing page titles and records without a fatal database or system-error page. Keep normal row selection and Info-based inspection available, including access to existing records through the current list navigation.

The selected-page summary must continue to identify the selected title and chapter and display the existing HTML Content preview, Internal Link URL, and External Link URL sections. Existing nonempty content and link values must remain inspectable after reload. Preserve the current preview presentation, including truncation; this task does not require displaying complete HTML. Chapter information in the summary must remain consistent with the complete chapter value displayed in the row. Retain displayed numeric placement orders as numbers in full, rather than shortening them or confusing them with status indicators.

Keep the list’s operational status squares for **Open New Window**, **Header**, **Sidebox**, **Footer**, **Mobile**, **Visible**, and **TOC**. Their current on/off indicators must remain visible. The Header control must successfully return to the list and persist a change from ON to OFF rather than producing a missing-table error or leaving the indicator unchanged. Each of the other status controls must toggle its intended flag, persist that change after reload, and leave the other status indicators on that record unchanged. Activating the same control again must allow restoration of its original state. These operations must not require opening a definition editor.

Preserve the **Display Order** selector and its choices: **Chapter/TOC**, **Header**, **Sidebox**, **Footer**, **Mobile**, **Page Title**, and **Page ID, Title**. Additional choices are not prohibited. Header ordering must continue to arrange displayed records by complete numeric Header order in nondecreasing order, with title ordering for equal Header orders under the existing collation. Choosing Header must survive a list reload. This preservation does not introduce new guarantees about alternative pagination modes or database-collation edge cases.

## API Contract

The public boundary for this task is browser-visible behavior within the authenticated EZ-Pages administration interface, not a new programmatic API.

- Opening the ordinary EZ-Pages route returns the existing operational list with inspection and Display Order available, but without definition-authoring actions or editable definition fields.
- Selecting an existing record by its normal row or Info control displays that record’s inspection summary without enabling definition editing or deletion.
- Opening either supported administration URL form with `action=new`, optionally accompanied by an existing `ezID`, returns or redirects to the ordinary list without an Insert or Update form.
- Opening either supported administration URL form with `action=delete` and an existing `ezID` returns or redirects to the ordinary list without a deletion question or confirmation control.
- Reloading the list or visiting these retired routes does not change the record’s previously displayed definition values or remove the record.
- Normal status-square interactions remain operational, return to the list, and expose their persisted result through the corresponding on/off indicator.

No PHP callable signatures, database representation, or particular redirect mechanism are prescribed. Removal of inactive server-side handlers is not itself required, and behavior of fabricated POST requests outside the permitted browser workflows is outside this contract. Do not expand the task into unrelated storefront, sanitizer, database, or plugin changes.
