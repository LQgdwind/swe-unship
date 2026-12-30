## Task Description
Retire the Geo Zones list’s selection-driven duplication workflow while preserving ordinary single-record management, and complete the deferred pending-Country persistence repair for existing Geo Zones.

Copying a Geo Zone can reproduce geographic coverage while retaining its Code. Administrators should instead create and review each Geo Zone explicitly. Remove the duplication action and associated selection affordances from `/admin/?app=geo_zones&doc=geo_zones`, without removing the editor, membership entry, or individual deletion.

The supplied first-round completion repairs Save without Add during creation of a new Geo Zone. The corresponding repair when editing an already saved Geo Zone was deferred to this round. Implement that repair now while preserving the creation behavior.

## Requirement Changes
**Retire list duplication and selection.** The Geo Zones list must no longer offer Duplicate as a visible or accessible user action. It must not display the With selected action area, per-record selection checkboxes, or the header selection-toggle control. Merely disabling these controls is insufficient: the retired workflow must not be offered to the user.

This applies on initial list entry and when newly created or multiple records are displayed. Clicking ordinary non-link record text, such as an ID or Zones-count cell, must not expose selection controls or Duplicate. Creating a record, reopening it, saving a metadata change, returning to the list, and reloading must not restore the retired controls.

Keep this removal local to the Geo Zones list. The Countries list must retain its row checkbox and the ability to toggle that checkbox on and back off by clicking an ordinary non-link record cell. Do not disable shared row-selection behavior across administration pages.

The retirement concerns the offered browser workflow. It does not require deletion of hidden, inaccessible markup or unreachable request handlers, and it does not specify responses to manually fabricated duplication requests. No new retirement error message is required.

**Complete the deferred existing-record repair.** When editing an already saved Geo Zone, selecting a Country in the pending membership row and clicking Save without Add must persist that membership. Reopening must show it as a saved row, including any pending Zone and City values supplied with it.

The repair must work for existing records both with and without saved memberships. Preserve retained saved membership identities and coverage rather than replacing them while appending the pending entry. Explicitly added entries and a pending entry must survive the same Save. Removing a saved membership while adding a pending entry must persist both changes. A pending entry for another city in the same Country must not replace the existing city-scoped membership.

Metadata changes made alongside the pending entry must persist. After reopening, an ordinary Save with no pending Country must retain the saved membership without appending it again. An empty pending Country must not invent a membership, even if City contains text.

## Features to Preserve
Retain Create New Geo Zone and both existing-record editor entry points: the record-name link and the pencil Edit link. Creation and editing must remain independent of list selection.

Code, Name, and Description must persist after saving and reopening. Subsequent edits to these fields must persist without losing unchanged metadata: changing Description must retain Code and Name, and changing Code and Name must retain the saved Description.

Preserve the existing editor boundaries:

- Creating a record with Code and Name, leaving the pending Country on `-- Select --`, and saving without Add must persist those fields without inventing a saved membership.
- The first-round creation repair remains required: selecting a pending Country and saving without Add must persist it. With Zone and City left at their empty All Zones and All cities choices, reopening must show the country-wide membership in the saved table body.
- Add must continue to place an explicitly entered membership in the table body. Saving with the pending Country cleared must retain that entry, including its selected Country, All Zones scope, and entered City.
- A saved membership’s Remove control must remove its displayed row, and Save must persist that removal. City text alone without a pending Country must not create a replacement membership.

Keep the distinction between saved membership rows in the table body and pending entry controls in the footer. A Country appearing as a dropdown option is not a saved membership. Country-wide All Zones behavior remains available; this task does not require named subdivisions to be available.

Retain individual deletion from an existing record’s editor, including its confirmation dialog. Accepting deletion must return to the list with that record absent. Other records must remain reopenable with their saved metadata intact.

## API Contract
The product interfaces are the existing signed-in administration pages and form controls:

- `/admin/?app=geo_zones&doc=geo_zones` displays the list and retains Create New Geo Zone, record-name links, and pencil Edit links, without offering the retired selection or duplication workflow.
- `/admin/?app=geo_zones&doc=edit_geo_zone` opens the creation editor. Existing-record links use this editor route with `geo_zone_id` identifying the record.
- Save persists metadata and membership changes and returns to the Geo Zones list. Reopening must reflect persisted values, not merely the previous form state.
- Add and saved-row Remove remain editor membership controls; they are not part of the retired list-selection capability.
- Confirmed Delete removes the record being edited and returns to the list without deleting other records.

For both creation and editing, a selected pending Country must be saved without Add. An empty pending Country contributes no pending membership and must not discard explicitly added or retained saved memberships.

No new backend API, PHP callable signature, response type, storage representation, or database schema change is prescribed. Do not broaden this change into alterations to checkout, tax calculation, other Geo Zone consumers, pagination, or country administration beyond preserving its stated selection behavior.
